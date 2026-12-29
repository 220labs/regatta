#!/usr/bin/env python3
"""discord-rig suite: strict loopback stand-in, custody, comms API 1, send proof, caps and G4 leak grep."""
from __future__ import annotations

import calendar
import json
import os
import plistlib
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
    texts: tuple[str, ...] = (),
) -> tuple[int, str, str]:
    """`texts`: the message words a `read` hands over by design, cut from what G4's grep sees (G4: every
    verb's output but `read`'s text)."""
    r = subprocess.run(
        [sys.executable, str(tool)] + args,
        input=stdin_text,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(cwd) if cwd else str(ROOT),
        timeout=30,
    )
    seen = r.stdout + "\n" + r.stderr
    for t in texts:
        seen = seen.replace(t, "")
    all_outputs.append(seen)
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


# Callers that are not attended (comms' is_attended): a `claude -p`, a job with no session and no tty, the rig's own
# scheduled run and a run with background tasks off, the last two inside a session that says it is attended.
UNATTENDED_SHAPES = (
    ("a claude -p (CLAUDE_CODE_SESSION_ATTENDED=0)", {"CLAUDE_CODE_SESSION_ATTENDED": "0"}),
    ("no session and no tty", {}),
    ("DISCORD_RIG_SCHEDULED", {"CLAUDE_CODE_SESSION_ATTENDED": "1", "DISCORD_RIG_SCHEDULED": "1"}),
    ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", {"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}),
)


def test_bot_pair(T: Path, srv: stub.StubServer) -> None:
    c = T / "c_pair"
    env = base_env(c, srv.base)
    cred = stub.BOT_CRED
    write_bot(c, {"token": cred, "bot_id": stub.BOT_ID})

    rc_nt, _, _ = run_cli(["bot", "pair", "--id"], env)
    check("bot pair --id (the hidden prompt) refuses non-tty", rc_nt, 2)
    rc_ns, _, _ = run_cli(["bot", "pair", "--id"], base_env(c, srv.base, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}))
    check("bot pair --id (the hidden prompt) refuses inside a session", rc_ns, 2)
    rc_un, _ = run_pty(["bot", "pair"], base_env(c, srv.base, {"REGATTA_UNATTENDED": "1"}))
    check("bot pair refuses unattended", rc_un, 2)
    # The landing review, 2026-12-14: only an attended session or the owner's terminal pairs; a typed id needs the terminal
    for label, extra in UNATTENDED_SHAPES:
        rc_x, _, _ = run_cli(["bot", "pair"], base_env(c, srv.base, extra))
        check("bot pair refuses %s" % label, rc_x, 2)
    rc_tid, _, _ = run_cli(["bot", "pair", "--replace", "--id", stub.OWNER_ID],
                           base_env(c, srv.base, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}))
    check("bot pair --id <value> refuses inside a session", rc_tid, 2)
    check("refused pairings leave bot.json unpaired",
          "owner_id" in json.loads((c / "config/discord-rig/bot.json").read_text(encoding="utf-8")), False)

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
    rc_ok, out_ok, err_ok = run_cli(["bot", "pair"], base_env(c, srv.base, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}))
    check("bot pair succeeds on solo app from an attended session, no tty", rc_ok, 0)
    has("bot pair from a session prints no owner id", out_ok + err_ok, stub.OWNER_ID, False)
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


def test_bot_set_from_vault(T: Path, srv: stub.StubServer) -> None:
    """The owner, 2026-12-13: an attended session sets the credential from the vault file, read in the rig's own
    process; an unattended run never does, and nothing the rig prints holds the credential."""
    c = T / "c_vault"
    vault = c / "vault.env"
    sess = {"CLAUDE_CODE_SESSION_ATTENDED": "1", "DISCORD_RIG_VAULT_FILE": str(vault)}
    env = base_env(c, srv.base, sess)
    p_bot = c / "config/discord-rig/bot.json"
    rc_nf, _, err_nf = run_cli(["bot", "set", "--from-vault"], env)
    check("bot set --from-vault refuses with no vault file", (rc_nf, p_bot.exists()), (2, False))
    vault.parent.mkdir(parents=True, exist_ok=True)
    vault.write_text("DISCORD_BOT_TOKEN=%s\n" % stub.BOT_CRED, encoding="utf-8")
    for label, extra in UNATTENDED_SHAPES:
        rc_x, _, _ = run_cli(["bot", "set", "--from-vault"], base_env(c, srv.base, dict(extra, DISCORD_RIG_VAULT_FILE=str(vault))))
        check("bot set --from-vault refuses %s" % label, (rc_x, p_bot.exists()), (2, False))
    live = base_env(c, srv.base, sess)
    live.pop("DISCORD_RIG_API")
    rc_seam, out_seam, err_seam = run_cli(["bot", "set", "--from-vault"], live)
    check("the vault seam is ignored on the live API: the config dir's file is read, none there",
          (rc_seam, "regatta/secrets/discord-rig.env" in err_seam, str(vault) in out_seam + err_seam, p_bot.exists()),
          (2, True, False, False))
    for var in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
        vault.write_text("DISCORD_BOT_TOKEN=%s\n" % stub.BOT_CRED, encoding="utf-8")
        rc_u, _, _ = run_cli(["bot", "set", "--from-vault"], base_env(c, srv.base, dict(sess, **{var: "1"})))
        check("bot set --from-vault refuses under %s" % var, (rc_u, p_bot.exists()), (2, False))
    vault.write_text("OTHER=1\nDISCORD_BOT_TOKEN=%s\nDISCORD_BOT_TOKEN=%s\n" % (stub.BOT_CRED, stub.BOT_CRED), encoding="utf-8")
    rc_2, out_2, err_2 = run_cli(["bot", "set", "--from-vault"], env)
    check("bot set --from-vault refuses a key held twice", (rc_2, p_bot.exists()), (2, False))
    has("a refused vault read prints no credential", out_2 + err_2 + err_nf, stub.BOT_CRED, False)
    vault.write_text("DISCORD_BOT_TOKEN=%s\n" % BAD_CRED, encoding="utf-8")
    srv.state.echo_cred_on_401 = True
    rc_401, out_401, err_401 = run_cli(["bot", "set", "--from-vault"], env)
    srv.state.echo_cred_on_401 = False
    check("bot set --from-vault refuses a 401 credential, nothing saved", (rc_401, p_bot.exists()), (2, False))
    has("a 401 vault credential is not printed", out_401 + err_401, BAD_CRED, False)
    vault.write_text("# the owner's\nexport DISCORD_BOT_TOKEN=\"%s\"\n" % stub.BOT_CRED, encoding="utf-8")
    srv.state.reset()
    rc_ok, out_ok, err_ok = run_cli(["bot", "set", "--from-vault"], env)
    check("bot set --from-vault succeeds from an attended session, no tty", rc_ok, 0)
    has("bot set --from-vault prints no credential", out_ok + err_ok, stub.BOT_CRED, False)
    check("bot.json from the vault: mode 600, the bot's id",
          (stat.S_IMODE(os.lstat(p_bot).st_mode), json.loads(p_bot.read_text(encoding="utf-8")).get("bot_id")),
          (0o600, stub.BOT_ID))
    rc_tty, _, _ = run_cli(["bot", "set"], env, stdin_text=stub.BOT_CRED + "\n")
    check("bot set without --from-vault still refuses inside a session", rc_tty, 2)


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
    check("send --to unlisted channel refuses", rc_to, 2)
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


# ---------------------------------------------------------------- ideas (S4)

IDEA_TEXTS = ("kettle-idea-one", "reply-idea-two", "uni-idea-three é\U0001F600")
LEFT_TEXTS = ("bot-own-words", "stranger-words", "system-words", "forwarded-words")
PAIRED = "2026-12-05T00:00:00Z"
CUT = HERE / "cut.py"


def snowflake(iso: str, seq: int = 0) -> str:
    import datetime as _dt
    when = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return str(((int(when.timestamp() * 1000) - 1420070400000) << 22) + seq)


def msg(seq: int, content: str, *, author: dict[str, Any] | None = None, mtype: int = 0,
        ref: dict[str, Any] | None = None, minute: int = 0) -> dict[str, Any]:
    iso = "2026-12-05T01:%02d:%02dZ" % (minute // 60, minute % 60)
    row: dict[str, Any] = {
        "id": snowflake(iso, seq), "type": mtype, "channel_id": stub.DM_ID,
        "author": author or {"id": stub.OWNER_ID, "username": "owner_ex", "flags": 0},
        "content": content, "timestamp": iso.replace("Z", ".000000+00:00"),
        "edited_timestamp": None, "attachments": [],
    }
    if ref is not None:
        row["message_reference"] = ref
    return row


def kinds_fixture() -> list[dict[str, Any]]:
    """Every kind the spec names, one each, with three ideas among them, and one owner message from before pairing."""
    old = msg(1, "before-pairing-words")
    old["id"] = snowflake("2026-12-04T23:00:00Z", 1)
    return [
        old,
        msg(10, IDEA_TEXTS[0], minute=1),
        msg(11, LEFT_TEXTS[0], author={"id": stub.BOT_ID, "username": "rigbot_ex", "bot": True}, minute=2),
        msg(12, LEFT_TEXTS[1], author={"id": stub.OTHER_OWNER_ID, "username": "owner_ex"}, minute=3),
        msg(13, LEFT_TEXTS[2], mtype=7, minute=4),
        msg(14, LEFT_TEXTS[3], ref={"type": 1, "channel_id": stub.DM_ID, "message_id": "900000000000000555"}, minute=5),
        dict(msg(15, "", minute=6), attachments=[{"id": "900000000000000777", "filename": "v.ogg"}]),
        msg(16, "  \n\t ", minute=7),
        msg(17, IDEA_TEXTS[1], mtype=19, ref={"type": 0, "message_id": "900000000000000556"}, minute=8),
        msg(18, IDEA_TEXTS[2], minute=9),
    ]


def ideas_case(T: Path, name: str, srv: stub.StubServer, messages: list[dict[str, Any]],
               host: str = "watchbox", ideas: bool = True) -> tuple[Path, dict[str, str], Path]:
    c = T / name
    write_host(c, host)
    write_bot(c, dict(paired_bot_doc(), paired_at=PAIRED))
    inbox = c / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    acct: dict[str, Any] = {"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox"}
    if ideas:
        acct["ideas"] = {"inbox": str(inbox)}
    write_book(c, [acct])
    srv.state.reset()
    srv.state.messages = list(messages)
    return c, base_env(c, srv.base), inbox


def notes(inbox: Path) -> list[str]:
    return sorted(p.name for p in inbox.iterdir())


def ideas_doc(c: Path) -> dict[str, Any]:
    return json.loads((c / "state/discord-rig/ideas.json").read_text(encoding="utf-8"))


def gets(srv: stub.StubServer) -> int:
    return sum(1 for x in srv.state.calls if x["method"] == "GET")


def test_ideas_gate(T: Path, srv: stub.StubServer) -> None:
    # Another host: decide's watch refuses before any call or write
    c, env, inbox = ideas_case(T, "i_other", srv, kinds_fixture(), host="otherbox")
    rc, _, err = run_cli(["ideas"], env)
    check("ideas on another host refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("another host refusal names the watch", err, "another host watches")
    check("ideas on another host writes no state and no note", ((c / "state/discord-rig").exists(), notes(inbox)), (False, []))

    # An account with no ideas inbox
    c, env, inbox = ideas_case(T, "i_noinbox", srv, kinds_fixture(), ideas=False)
    rc, _, err = run_cli(["ideas"], env)
    check("ideas with no inbox on the account refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("no inbox refusal says so", err, "no ideas inbox")

    # No account in the book, and no comms
    c, env, inbox = ideas_case(T, "i_nobook", srv, kinds_fixture())
    write_book(c, [])
    rc, _, _ = run_cli(["ideas"], env)
    check("ideas with no discord account refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    rc, _, _ = run_cli(["ideas"], env, tool=make_alt_tree(T / "tree_ideas_nc", with_comms=False))
    check("ideas without comms refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))

    # A confidential caller on the public account: read only
    c, env, inbox = ideas_case(T, "i_conf", srv, kinds_fixture())
    conf_repo = c / "projects" / "confrepo"
    make_git_repo(conf_repo)
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps({"repos": {"confrepo": {}}, "scopes": {
        "qz-sealed": {"confidential": True, "repos": ["confrepo"]}}}) + "\n", encoding="utf-8")
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(c / "projects") + "\n", encoding="utf-8")
    cenv = dict(env, CLAUDE_REPOS_JSON=str(reg_p))
    rc, _, err = run_cli(["ideas"], cenv, cwd=conf_repo)
    check("ideas from a confidential caller refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("confidential ideas refusal says read only", err, "read only")
    check("confidential ideas refusal files nothing", notes(inbox), [])

    # Unpaired bot, a 401 latch, a malformed state, an inbox or state folder that will not write: 0 calls
    c, env, inbox = ideas_case(T, "i_unpaired", srv, kinds_fixture())
    cred = stub.BOT_CRED
    write_bot(c, {"token": cred, "bot_id": stub.BOT_ID})
    rc, _, _ = run_cli(["ideas"], env)
    check("ideas on an unpaired bot refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))

    c, env, inbox = ideas_case(T, "i_badstate", srv, kinds_fixture())
    sd = c / "state/discord-rig"
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "ideas.json").write_text("{not json\n", encoding="utf-8")
    os.chmod(sd / "ideas.json", 0o600)
    rc, _, _ = run_cli(["ideas"], env)
    check("a malformed ideas.json refuses with 0 calls, never a fresh start", (rc, len(srv.state.calls)), (2, 0))
    rc, _, _ = run_cli(["ideas", "--dry-run"], env)
    check("a malformed ideas.json refuses a dry run too", (rc, len(srv.state.calls)), (2, 0))

    c, env, inbox = ideas_case(T, "i_roinbox", srv, kinds_fixture())
    os.chmod(inbox, 0o500)
    try:
        rc, _, err = run_cli(["ideas"], env)
    finally:
        os.chmod(inbox, 0o700)
    check("an inbox that will not write refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("unwritable inbox refusal says so", err, "not writable")

    c, env, inbox = ideas_case(T, "i_rostate", srv, kinds_fixture())
    sd = c / "state/discord-rig"
    sd.mkdir(parents=True, exist_ok=True)
    os.chmod(sd, 0o500)
    try:
        rc, _, _ = run_cli(["ideas"], env)
    finally:
        os.chmod(sd, 0o700)
    check("a state folder that will not write refuses with 0 calls and no note", (rc, len(srv.state.calls), notes(inbox)), (2, 0, []))

    # One run at a time: a held lock refuses
    c, env, inbox = ideas_case(T, "i_lock", srv, kinds_fixture())
    sd = c / "state/discord-rig"
    sd.mkdir(parents=True, exist_ok=True)
    os.chmod(sd, 0o700)
    import fcntl
    lfd = os.open(str(sd / "ideas.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lfd, fcntl.LOCK_EX)
    try:
        rc, _, err = run_cli(["ideas"], env)
    finally:
        fcntl.flock(lfd, fcntl.LOCK_UN)
        os.close(lfd)
    check("a second ideas run on this host refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("the lock refusal says another run is going", err, "another `ideas` run")


def test_ideas_kinds(T: Path, srv: stub.StubServer) -> None:
    fixture = kinds_fixture()
    c, env, inbox = ideas_case(T, "i_kinds", srv, fixture)
    sd = c / "state/discord-rig"

    rc, out, _ = run_cli(["ideas", "--dry-run"], env)
    check("ideas --dry-run exits 0", rc, 0)
    has("dry run counts three ideas", out, "3 ideas would file")
    check("dry run writes nothing: no state, no lock, no note, no receipt",
          (sd.exists(), notes(inbox), srv.state.reactions, {x["method"] for x in srv.state.calls}), (False, [], [], {"GET"}))
    check("the first page starts at the pairing's time", srv.state.calls[0]["path"].split("after=")[1].split("&")[0], snowflake(PAIRED))

    srv.state.calls.clear()
    rc, out, _ = run_cli(["ideas"], env)
    check("ideas exits 0", rc, 0)
    has("ideas prints its summary with every kind left", out,
        "3 ideas filed; left: 1 bot's own, 1 not the owner, 1 system, 1 forward, 1 not text, 1 blank")
    ideas = [m for m in fixture if m["content"] in IDEA_TEXTS]
    want = sorted("discord-%s.md" % m["id"] for m in ideas)
    check("only the three ideas are filed, each as discord-<message id>.md", notes(inbox), want)
    check("each note is the message's content as typed",
          [(inbox / ("discord-%s.md" % m["id"])).read_text(encoding="utf-8") for m in ideas], [t + "\n" for t in IDEA_TEXTS])
    check("each note is dated by its message",
          [int(os.stat(inbox / ("discord-%s.md" % m["id"])).st_mtime) for m in ideas],
          [calendar.timegm(time.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) for m in ideas])
    check("each idea gets one receipt, the encoded thumbs up", srv.state.reactions, [(m["id"], "\U0001F44D") for m in ideas])
    doc = ideas_doc(c)
    check("ideas.json records the three filed ids", sorted(doc["filed"]), sorted(m["id"] for m in ideas))
    check("the cursor is the last message read", doc["cursor"], fixture[-1]["id"])
    for f in ("ideas.json", "last-run.json"):
        check("%s is mode 0600" % f, stat.S_IMODE(os.lstat(sd / f).st_mode), 0o600)
    last = json.loads((sd / "last-run.json").read_text(encoding="utf-8"))
    check("last-run.json records exit 0 and counts by kind",
          (last["exit"], last["counts"].get("idea"), last["counts"].get("forward"), last["counts"].get("system")), (0, 3, 1, 1))

    # A second run files nothing twice and reads one page from the cursor
    srv.state.calls.clear()
    rc, out, _ = run_cli(["ideas"], env)
    check("a second run files nothing and reacts to nothing",
          (rc, notes(inbox), len(srv.state.reactions), gets(srv)), (0, want, 3, 1))
    has("a second run says 0 ideas filed", out, "0 ideas filed")

    # An edit of a filed message, read again after Sparks moved the note away: never filed twice
    for n in notes(inbox):
        (inbox / n).unlink()
    srv.state.messages[1] = dict(srv.state.messages[1], content="kettle-idea-edited", edited_timestamp="2026-12-05T02:00:00.000000+00:00")
    st = ideas_doc(c)
    st["cursor"] = snowflake(PAIRED)
    (sd / "ideas.json").write_text(json.dumps(st), encoding="utf-8")
    rc, out, _ = run_cli(["ideas"], env)
    check("a re-read of filed ids, one edited, files nothing", (rc, notes(inbox)), (0, []))
    has("they are counted as filed before", out, "3 filed before")

    # check's line 8 on the watch host: fresh and 0 is owed only for missing schedule; stale or failed is FAIL
    _, out_chk, _ = run_cli(["check"], env)
    l8 = out_chk.splitlines()[7]
    check("check line 8 owed with fresh run and missing schedule", (l8.startswith("owed"), "exited 0" in l8, "(S5)" not in l8), (True, True, True))
    last = json.loads((sd / "last-run.json").read_text(encoding="utf-8"))
    (sd / "last-run.json").write_text(json.dumps(dict(last, at="2026-01-01T00:00:00Z")), encoding="utf-8")
    _, out_chk, _ = run_cli(["check"], env)
    has("check line 8 FAIL when the last run is over 12 h old", out_chk.splitlines()[7], "FAIL")
    (sd / "last-run.json").write_text(json.dumps(dict(last, exit=2)), encoding="utf-8")
    _, out_chk, _ = run_cli(["check"], env)
    has("check line 8 FAIL when the last run exited 2", out_chk.splitlines()[7], "FAIL")
    write_host(c, "otherbox")
    _, out_chk, _ = run_cli(["check"], env)
    has("check line 8 ok on another host whatever the last run", out_chk.splitlines()[7], "ok")

    # A note of that name holding exactly the text is taken as its own; other text stops the run
    c, env, inbox = ideas_case(T, "i_own", srv, [msg(30, "own-note-words", minute=1)])
    mid = srv.state.messages[0]["id"]
    (inbox / ("discord-%s.md" % mid)).write_text("own-note-words\n", encoding="utf-8")
    rc, out, _ = run_cli(["ideas"], env)
    check("an exact note of that name is taken as its own, never a second one",
          (rc, notes(inbox), mid in ideas_doc(c)["filed"]), (0, ["discord-%s.md" % mid], True))
    c, env, inbox = ideas_case(T, "i_clash", srv, [msg(31, "clash-new-words", minute=1)])
    mid = srv.state.messages[0]["id"]
    (inbox / ("discord-%s.md" % mid)).write_text("clash-old-words\n", encoding="utf-8")
    rc, _, err = run_cli(["ideas"], env)
    check("a note of that name with other text stops the run, no reaction",
          (rc, (inbox / ("discord-%s.md" % mid)).read_text(encoding="utf-8"), srv.state.reactions), (2, "clash-old-words\n", []))
    has("the clash refusal names other text", err, "other text")

    # A cursor from another DM (a new bot or owner) starts again at this pairing; the same DM keeps its cursor
    import hashlib
    before, after_p = msg(40, "pre-pair-words", minute=1), msg(41, "post-pair-words", minute=1200)
    for same, label in ((False, "another DM's cursor starts again at the pairing"), (True, "the same DM's cursor is kept")):
        c, env, inbox = ideas_case(T, "i_repair_%s" % same, srv, [before, after_p])
        write_bot(c, dict(paired_bot_doc(), paired_at="2026-12-05T01:10:00Z"))
        tag = hashlib.sha256(stub.DM_ID.encode()).hexdigest()[:12] if same else "0123456789ab"
        sd = c / "state/discord-rig"
        sd.mkdir(parents=True, exist_ok=True)
        os.chmod(sd, 0o700)
        (sd / "ideas.json").write_text(json.dumps({"v": 1, "cursor": snowflake(PAIRED), "dm": tag, "filed": {}}), encoding="utf-8")
        os.chmod(sd / "ideas.json", 0o600)
        rc, _, _ = run_cli(["ideas"], env)
        want_n = ["discord-%s.md" % m["id"] for m in ((before, after_p) if same else (after_p,))]
        check(label, (rc, notes(inbox)), (0, sorted(want_n)))

    # A refusal after the lock (an inbox that stopped writing) is recorded: check's line 8 fails
    c, env, inbox = ideas_case(T, "i_lastfail", srv, [msg(42, "last-fail-words", minute=1)])
    rc, _, _ = run_cli(["ideas"], env)
    os.chmod(inbox, 0o500)
    try:
        rc2, _, _ = run_cli(["ideas"], env)
    finally:
        os.chmod(inbox, 0o700)
    last = json.loads((c / "state/discord-rig/last-run.json").read_text(encoding="utf-8"))
    _, out_chk, _ = run_cli(["check"], env)
    check("a refusal after the lock writes last-run exit 2 and fails check line 8",
          (rc, rc2, last["exit"], out_chk.splitlines()[7].startswith("FAIL")), (0, 2, 2, True))

    # An account with no watch host: check says so, as ideas refuses
    c, env, inbox = ideas_case(T, "i_nowatch", srv, [])
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "ideas": {"inbox": str(inbox)}}])
    _, out_chk, _ = run_cli(["check"], env)
    has("check line 8 FAIL names a missing watch host", out_chk.splitlines()[7], "FAIL  intake: the account names no watch host")

    # A receipt Discord will not set leaves the note filed and the run whole
    c, env, inbox = ideas_case(T, "i_noreceipt", srv, [msg(32, "receipt-less-words", minute=1)])
    srv.state.fail_status = 403
    rc, _, err = run_cli(["ideas"], env)
    check("a refused receipt still files the idea and exits 0", (rc, len(notes(inbox))), (0, 1))
    has("the refused receipt is warned about", err, "did not set")


def test_ideas_pages(T: Path, srv: stub.StubServer) -> None:
    many = [msg(100 + i, "page-idea-%03d" % i, minute=i) for i in range(150)]
    c, env, inbox = ideas_case(T, "i_pages", srv, many)
    rc, out, _ = run_cli(["ideas"], env)
    check("two pages (150 messages) file every idea", (rc, len(notes(inbox)), gets(srv)), (0, 150, 2))
    has("two pages summary", out, "150 ideas filed")
    check("the second page starts after the first page's last id",
          [x["path"].split("after=")[1].split("&")[0] for x in srv.state.calls if x["method"] == "GET"][1], many[99]["id"])

    full = [msg(400 + i, "full-idea-%03d" % i, minute=i) for i in range(200)]
    c, env, inbox = ideas_case(T, "i_full", srv, full)
    rc, _, _ = run_cli(["ideas"], env)
    check("two full pages read a third, empty, page and stop", (rc, len(notes(inbox)), gets(srv)), (0, 200, 3))

    # A 429 on the second page: wait printed, exit 2, no retry, the cursor at the last whole idea
    c, env, inbox = ideas_case(T, "i_429page", srv, many)
    srv.state.fail_routes = {"/channels/{id}/messages": (1, 429)}
    rc, _, err = run_cli(["ideas"], env)
    check("a 429 on the second page exits 2 after one try", (rc, gets(srv)), (2, 2))
    has("the 429 prints its wait", err, "1.5s")
    check("the first page is filed and the cursor is its last idea", (len(notes(inbox)), ideas_doc(c)["cursor"]), (100, many[99]["id"]))
    last = json.loads((c / "state/discord-rig/last-run.json").read_text(encoding="utf-8"))
    check("last-run.json records exit 2 and the ideas filed", (last["exit"], last["counts"]["idea"]), (2, 100))
    srv.state.fail_routes = {}
    rc, _, _ = run_cli(["ideas"], env)
    check("the next run files the rest", (rc, len(notes(inbox))), (0, 150))

    # A 429 on a receipt mid-run: the idea it was for is whole (note, state, cursor), the run ends
    three = [msg(600 + i, "rate-idea-%d" % i, minute=i) for i in range(3)]
    c, env, inbox = ideas_case(T, "i_429react", srv, three)
    srv.state.fail_routes = {"/channels/{id}/messages/{id}/reactions": (1, 429)}
    rc, _, err = run_cli(["ideas"], env)
    check("a 429 on the second receipt exits 2 with two ideas whole",
          (rc, len(notes(inbox)), ideas_doc(c)["cursor"]), (2, 2, three[1]["id"]))
    has("the receipt 429 prints its wait", err, "wait 1.5s")
    srv.state.fail_routes = {}
    rc, _, _ = run_cli(["ideas"], env)
    check("the next run files the third and nothing twice", (rc, notes(inbox)), (0, sorted("discord-%s.md" % m["id"] for m in three)))

    # A 401: the run ends, check fails until bot set, the next run calls nothing
    c, env, inbox = ideas_case(T, "i_401", srv, three)
    srv.state.fail_routes = {"/channels/{id}/messages/{id}/reactions": (1, 401)}
    rc, _, err = run_cli(["ideas"], env)
    check("a 401 mid-run ends it (exit 2)", (rc, len(notes(inbox))), (2, 2))
    has("the 401 refusal says bot set", err, "bot set")
    srv.state.fail_routes = {}
    srv.state.calls.clear()
    rc, _, _ = run_cli(["ideas"], env)
    check("after a 401 the next ideas run makes 0 calls", (rc, len(srv.state.calls)), (2, 0))
    _, out_chk, _ = run_cli(["check"], env)
    has("after a 401 check line 2 fails", out_chk.splitlines()[1], "FAIL")


def test_ideas_cuts(T: Path, srv: stub.StubServer) -> None:
    three = [msg(700 + i, "cut-idea-%d" % i, minute=i) for i in range(3)]
    want = sorted("discord-%s.md" % m["id"] for m in three)
    # Cut after the cursor and before the receipt, the second idea never gets one: nothing reads it again
    receipts = {"note": 3, "state": 3, "cursor": 2, "reaction": 3}
    for stage in ("note", "state", "cursor", "reaction"):
        c, env, inbox = ideas_case(T, "i_cut_%s" % stage, srv, three)
        r = subprocess.run([sys.executable, str(CUT), str(TOOL), stage, "2"], capture_output=True, text=True,
                           env=env, cwd=str(ROOT), timeout=30)
        all_outputs.append(r.stdout + "\n" + r.stderr)
        check("a run cut after the second idea's %s dies there" % stage, (r.returncode, len(notes(inbox))), (9, 2))
        rc, _, _ = run_cli(["ideas"], env)
        doc = ideas_doc(c)
        check("after a cut at %s the next run files each idea once" % stage,
              (rc, notes(inbox), sorted(doc["filed"]), doc["cursor"]), (0, want, sorted(m["id"] for m in three), three[-1]["id"]))
        check("after a cut at %s the receipts" % stage, len({mid for mid, _ in srv.state.reactions}), receipts[stage])


def _write_install_stubs(c: Path) -> tuple[Path, Path]:
    bdir = c / "bin"
    bdir.mkdir(parents=True, exist_ok=True)
    lc = bdir / "launchctl"
    lc.write_text("""#!/usr/bin/env python3
import os, pathlib, sys
d = pathlib.Path(%r)
(d / "lc.calls").open("a").write(" ".join(sys.argv[1:]) + "\\n")
a = sys.argv[1:]
if a and a[0] == "print":
    if not (d / "lc.loaded").exists():
        sys.exit(113)
    print(f"{a[1]} = {{")
    if (d / "lc.running").exists():
        print("\\tstate = running")
        print("\\tpid = 4242")
    print("}")
elif a and a[0] == "bootstrap":
    (d / "lc.loaded").write_text("1")
elif a and a[0] == "bootout":
    if not (d / "lc.loaded").exists():
        sys.exit(3)
    (d / "lc.loaded").unlink()
""" % str(c), encoding="utf-8")
    lc.chmod(0o755)
    gh = bdir / "gh"
    gh.write_text("""#!/usr/bin/env python3
import json, pathlib, sys
d = pathlib.Path(%r)
mode = (d / "gh.mode").read_text().strip() if (d / "gh.mode").exists() else ""
a = sys.argv[1:]
(d / "gh.calls").open("a").write(" ".join(a) + "\\n")
if a[:2] == ["auth", "status"]:
    sys.exit(1 if mode == "auth_fail" else 0)
if a[:1] == ["api"] and len(a) >= 2:
    if a[1].endswith("/labels/bug"):
        sys.exit(1 if mode == "no_bug" else 0) if mode == "no_bug" else print("bug")
        sys.exit(0)
    print("false" if mode == "no_issues" else "true")
elif a[:2] == ["issue", "list"]:
    if mode == "list_nonlist":
        print("null")
        sys.exit(0)
    iss = d / "gh.issues"
    rows = [json.loads(ln) for ln in iss.read_text().splitlines() if ln.strip()] if iss.exists() else []
    print(json.dumps([{"title": r["title"]} for r in rows]))
elif a[:2] == ["issue", "create"]:
    if mode == "create_fail":
        sys.exit(1)
    row = {a[i].lstrip("-"): a[i + 1] for i in range(2, len(a) - 1, 2)}
    (d / "gh.issues").open("a").write(json.dumps(row) + "\\n")
""" % str(c), encoding="utf-8")
    gh.chmod(0o755)
    (c / "config/helm").mkdir(parents=True, exist_ok=True)
    (c / "config/helm/logbook-repo").write_text("ci-org/logbook\n", encoding="utf-8")
    return lc, gh


def _test_install_and_scope(T: Path, srv: stub.StubServer) -> None:
    c, env, _ = ideas_case(T, "s5_ins", srv, [msg(1, "s5-idea-note", minute=1)])
    lc, _ = _write_install_stubs(c)
    env.update({
        "DISCORD_RIG_MAIN_TOOL": str(TOOL),
        "DISCORD_RIG_LAUNCH_DIR": str(c / "launch"),
        "DISCORD_RIG_LAUNCHCTL": str(lc),
        "DISCORD_RIG_JOB_PATH": "%s:%s" % (c / "bin", env.get("PATH", "/usr/bin:/bin")),
        "DISCORD_RIG_RETRY_SEC": "0",
    })
    check("install --check exits 1 before install", run_cli(["install", "--check"], env)[0], 1)
    for bad in ("auth_fail", "no_issues", "no_bug"):
        (c / "gh.mode").write_text(bad)
        check("install --check owes on logbook %s" % bad, run_cli(["install", "--schedule", "--check"], env)[0], 1)
        check("install --schedule refuses logbook %s" % bad, run_cli(["install", "--schedule"], env)[0], 2)
    (c / "gh.mode").unlink()

    stale = c / "stale_tool"
    stale.write_text(TOOL.read_text(encoding="utf-8") + "\n# stale\n", encoding="utf-8")
    mismatch = dict(env, DISCORD_RIG_MAIN_TOOL=str(stale))
    check("install --check exits 1 on main-checkout mismatch", run_cli(["install", "--check"], mismatch)[0], 1)
    check("install --schedule refuses main-checkout mismatch", run_cli(["install", "--schedule"], mismatch)[0], 2)

    (c / "lc.calls").unlink(missing_ok=True)
    rc_dry, out_dry, _ = run_cli(["install", "--dry-run"], env)
    check("install --dry-run writes no plist", (rc_dry, (c / "launch").exists(), (c / "lc.calls").exists()), (0, False, False))
    has("install --dry-run describes target and interval", out_dry, "StartInterval 900 s")

    for var in ("REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "DISCORD_RIG_SCHEDULED"):
        check("install --schedule refuses %s" % var, run_cli(["install", "--schedule"], dict(env, **{var: "1"}))[0], 2)
        check("install --unschedule refuses %s" % var, run_cli(["install", "--unschedule"], dict(env, **{var: "1"}))[0], 2)

    check("send --self proves DM for check line 6", run_cli(["send", "--self", CANARY], env)[0], 0)
    srv.state.calls.clear()
    rc_in, _, _ = run_cli(["install", "--schedule"], env)
    pl_p = c / "launch/dev.regatta.discord-rig.ideas.plist"
    pl = plistlib.loads(pl_p.read_bytes())
    check("install --schedule sets 900s interval and scope-free cwd",
          (rc_in, pl["StartInterval"], pl["WorkingDirectory"], pl["ProgramArguments"]),
          (0, 900, "/", ["/usr/bin/python3", str(TOOL), "ideas"]))
    check("install --schedule --check exits 0 when ready", run_cli(["install", "--schedule", "--check"], env)[0], 0)

    # Scheduled run fills last-run.json, then check exits 0 with all 8 lines ok; repeat install is idempotent
    check("scheduled ideas run succeeds", run_cli(["ideas"], dict(env, DISCORD_RIG_SCHEDULED="1"))[0], 0)
    rc_c8, out_c8, _ = run_cli(["check"], env)
    check("check exits 0 once scheduled and last run exited 0", rc_c8, 0)
    has("check line 8 ok when scheduled", out_c8.splitlines()[7], "ok    intake: scheduled")

    calls_before = (c / "lc.calls").read_text()
    check("repeat install --schedule is idempotent", run_cli(["install", "--schedule"], env)[0], 0)
    check("idempotent install adds no bootstrap call", "bootstrap" in (c / "lc.calls").read_text()[len(calls_before):], False)

    (c / "lc.running").write_text("1")
    check("install --schedule refuses while job is running", run_cli(["install", "--schedule"], env)[0], 2)
    (c / "lc.running").unlink()

    # Scope-free working directory: open-scope repo cwd refuses watch; plist WorkingDirectory ('/') succeeds
    proj = c / "projects"
    open_repo = proj / "openrepo"
    make_git_repo(open_repo)
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps({
        "repos": {"openrepo": {}},
        "scopes": {"open-work": {"repos": ["openrepo"]}},
    }), encoding="utf-8")
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(proj) + "\n", encoding="utf-8")
    rc_sc, _, err_sc = run_cli(["ideas", "--dry-run"], env, cwd=open_repo)
    check("ideas from open-scope repo refuses watch", rc_sc, 2)
    has("scope refusal says watch runs in account scope", err_sc, "account's own scope")
    job_env = dict(pl["EnvironmentVariables"], DISCORD_RIG_API=srv.base, DISCORD_RIG_TIMEOUT="5")
    r_job = subprocess.run([sys.executable] + pl["ProgramArguments"][1:] + ["--dry-run"],
                           cwd=pl["WorkingDirectory"], env=job_env, capture_output=True, text=True, timeout=30)
    all_outputs.append(r_job.stdout + "\n" + r_job.stderr)
    check("plist WorkingDirectory ('/') succeeds on watch", r_job.returncode, 0)

    # Damaged plist fails check line 8; unschedule cleans plist & flips line 8 back to owed
    raw_pl = pl_p.read_bytes()
    pl_p.write_text("<broken", encoding="utf-8")
    has("damaged plist fails check line 8", run_cli(["check"], env)[1].splitlines()[7], "FAIL")
    pl_p.write_bytes(raw_pl)
    check("install --unschedule exits 0 and removes plist", (run_cli(["install", "--unschedule"], env)[0], pl_p.exists()), (0, False))
    has("check line 8 back to owed after unschedule", run_cli(["check"], env)[1].splitlines()[7], "owed")
    check("repeat install --unschedule is idempotent", run_cli(["install", "--unschedule"], env)[0], 0)


def _test_book_on_drive(T: Path, srv: stub.StubServer) -> None:
    """A book linked into a cloud drive: the job goes through claude-host, and one that does not says so."""
    c, env, inbox = ideas_case(T, "s7_drive", srv, [msg(1, "s7-drive-idea", minute=1)])
    lc, _ = _write_install_stubs(c)
    drive, book = c / "drive", c / "config/comms/book.json"
    drive.mkdir()
    book.rename(drive / "book.json")
    book.symlink_to(drive / "book.json")
    host, rc_hosts = c / "bin/claude-host", c / "bin/rc-hosts"
    host.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    host.chmod(0o755)
    rc_hosts.write_text("import pathlib, sys\nd = pathlib.Path(%r)\n"
                        "ok = sys.argv[1:] == ['--launcher', __file__] and not (d / 'ungranted').exists()\n"
                        "print(d / 'bin/claude-host') if ok else sys.exit(1)\n" % str(c), encoding="utf-8")
    env.update({
        "DISCORD_RIG_MAIN_TOOL": str(TOOL), "DISCORD_RIG_LAUNCH_DIR": str(c / "launch"),
        "DISCORD_RIG_LAUNCHCTL": str(lc), "DISCORD_RIG_RETRY_SEC": "0", "DISCORD_RIG_RC_HOSTS": str(rc_hosts),
        "DISCORD_RIG_JOB_PATH": "%s:%s" % (c / "bin", env.get("PATH", "/usr/bin:/bin")),
        "REGATTA_DRIVE_ROOTS": str(drive), "REGATTA_CLAUDE_HOST": "0",
    })
    pl_p = c / "launch/dev.regatta.discord-rig.ideas.plist"
    (c / "ungranted").write_text("")
    rc, _, err = run_cli(["install", "--schedule"], env)
    check("a Drive book with no ready claude-host schedules nothing", (rc, pl_p.exists()), (2, False))
    has("and says what the job lacks", err, "claude-host is not ready")
    check("install --dry-run refuses there too", run_cli(["install", "--dry-run"], env)[0], 2)
    (c / "ungranted").unlink()
    has("a ready host's dry run names the program", run_cli(["install", "--dry-run"], env)[1], "--job discord-ideas")
    check("a Drive book schedules", run_cli(["install", "--schedule"], env)[0], 0)
    doc = plistlib.loads(pl_p.read_bytes())
    check("its job starts claude-host, rc-hosts and the rig's row", doc["ProgramArguments"],
          [str(host), "/usr/bin/python3", str(rc_hosts), "--job", "discord-ideas"])
    check("install --check is ok before the first run is due", run_cli(["install", "--check"], env)[0], 0)
    ready = rc_hosts.read_text(encoding="utf-8")
    rc_hosts.write_text(ready + "(d / 'ungranted').write_text('')\n", encoding="utf-8")  # it answers once
    check("install --check asks for claude-host once", run_cli(["install", "--check"], env)[0], 0)
    rc_hosts.write_text(ready, encoding="utf-8")
    (c / "ungranted").unlink()

    # The bare job of an older install: owed, though this caller reads the book
    bare = dict(doc, ProgramArguments=["/usr/bin/python3", str(TOOL), "ideas"])
    pl_p.write_bytes(plistlib.dumps(bare))
    rc, out, _ = run_cli(["install", "--check"], env)
    check("install --check owes a bare job on a Drive book", (rc, "schedule differs" in out), (1, True))
    pl_p.write_bytes(plistlib.dumps(doc))

    # Two intervals and no record: red in both checks, not `no run here yet`
    old = pl_p.stat().st_mtime - 3600
    os.utime(pl_p, (old, old))
    rc, out, _ = run_cli(["install", "--check"], env)
    check("install --check fails a job that never finished a run", (rc, "no run has finished" in out), (1, True))
    has("check line 8 fails it too", run_cli(["check"], env)[1].splitlines()[7], "FAIL")

    check("a run by hand files the idea", (run_cli(["ideas"], env)[0], len(notes(inbox))), (0, 1))
    check("and does not speak for the job", (run_cli(["install", "--check"], env)[0],
          run_cli(["check"], env)[1].splitlines()[7].startswith("FAIL")), (1, True))

    job = dict(env, DISCORD_RIG_SCHEDULED="1", PATH=env["DISCORD_RIG_JOB_PATH"])
    srv.state.calls.clear()
    rc, _, err = run_cli(["ideas"], job)
    check("a scheduled run outside claude-host refuses with 0 calls", (rc, len(srv.state.calls)), (2, 0))
    has("and names the way back", err, "did not start through claude-host")
    last = json.loads((c / "state/discord-rig/last-run.json").read_text(encoding="utf-8"))
    check("a refusal before the lock is on record", last["exit"], 2)
    check("install --check fails on that record", run_cli(["install", "--check"], env)[0], 1)
    ago = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60))
    last_p = c / "state/discord-rig/last-run.json"
    last_p.write_text(json.dumps(dict(last, at=ago, job={"at": ago, "exit": 2})), encoding="utf-8")
    os.utime(pl_p)
    check("a record from before the plist is not its job's", run_cli(["install", "--check"], env)[0], 0)
    os.utime(pl_p, (old, old))
    check("the same run under claude-host ends well", run_cli(["ideas"], dict(job, REGATTA_CLAUDE_HOST="1"))[0], 0)
    check("and install --check is ok again", run_cli(["install", "--check"], env)[0], 0)
    good = json.loads(last_p.read_text(encoding="utf-8"))
    del good["job"]
    last_p.write_text(json.dumps(good), encoding="utf-8")
    check("a run by hand keeps a record from before the job field",
          (run_cli(["ideas"], env)[0], run_cli(["install", "--check"], env)[0]), (0, 0))

    # Refusals that are no run of this host's leave the record alone
    write_host(c, "otherbox")
    check("another host's watch refuses and keeps the record", (run_cli(["ideas"], dict(job, REGATTA_CLAUDE_HOST="1"))[0],
          json.loads((c / "state/discord-rig/last-run.json").read_text(encoding="utf-8"))["exit"]), (2, 0))


def _test_refusal_on_record(T: Path, srv: stub.StubServer) -> None:
    """After a good run, a scheduled run that refuses before its first call fails check line 8 at once."""
    c, env, inbox = ideas_case(T, "s7_refusal", srv, [msg(1, "s7-refusal-idea", minute=1)])
    job, last = dict(env, DISCORD_RIG_SCHEDULED="1"), c / "state/discord-rig/last-run.json"

    def after(run_env: dict[str, str]) -> tuple[int, int, bool]:
        rc = run_cli(["ideas"], run_env)[0]
        line = run_cli(["check"], env)[1].splitlines()[7]
        return rc, json.loads(last.read_text(encoding="utf-8"))["exit"], line.startswith("FAIL")

    check("a good scheduled run is on record", after(job), (0, 0, False))
    check("a bad DISCORD_RIG_TIMEOUT is on record", after(dict(job, DISCORD_RIG_TIMEOUT="abc")), (2, 2, True))
    check("the next good run clears it", after(job), (0, 0, False))
    inbox.rename(c / "inbox-gone")
    check("a missing inbox is on record", after(job), (2, 2, True))


def _test_systemd_launchctl(T: Path, srv: stub.StubServer) -> None:
    c, env, _ = ideas_case(T, "s5_sysd", srv, [msg(1, "s5-sysd-idea", minute=1)])
    _write_install_stubs(c)
    sd, un = c / "sd", c / "units"
    sd.mkdir(parents=True, exist_ok=True)
    sctl = c / "bin/systemctl"
    sctl.write_text("""#!/usr/bin/env python3
import pathlib, sys
sd, un = pathlib.Path(%r), pathlib.Path(%r)
a = [x for x in sys.argv[1:] if x != "--user"]
verb = a[0] if a else ""
units = [x for x in a[1:] if not x.startswith("-") and x not in ("Id", "LoadState", "ActiveState", "MainPID")]
if verb == "show":
    print("\\n\\n".join(f"Id={u}\\nLoadState={'loaded' if (un/u).exists() else 'not-found'}\\n"
                        f"ActiveState={'active' if (sd/(u+'.on')).exists() else 'inactive'}\\nMainPID=0" for u in units))
elif verb in ("start", "restart"):
    [(sd / (u + ".on")).write_text("") for u in units]
elif verb == "stop":
    [(sd / (u + ".on")).unlink(missing_ok=True) for u in units]
""" % (str(sd), str(un)), encoding="utf-8")
    sctl.chmod(0o755)
    srun = c / "bin/systemd-run"
    srun.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    srun.chmod(0o755)
    env.update({
        "DISCORD_RIG_MAIN_TOOL": str(TOOL),
        "DISCORD_RIG_OS": "Linux",
        "DISCORD_RIG_LAUNCH_DIR": str(c / "launch"),
        "DISCORD_RIG_JOB_PATH": "%s:%s" % (c / "bin", env.get("PATH", "/usr/bin:/bin")),
        "DISCORD_RIG_RETRY_SEC": "0",
        "SYSTEMD_LAUNCHCTL_UNITS": str(un),
        "SYSTEMD_LAUNCHCTL_SYSTEMCTL": str(sctl),
        "SYSTEMD_LAUNCHCTL_RUN": str(srun),
    })
    check("systemd-launchctl install --schedule exits 0", run_cli(["install", "--schedule"], env)[0], 0)
    svc = (un / "dev.regatta.discord-rig.ideas.service").read_text(encoding="utf-8")
    tmr = (un / "dev.regatta.discord-rig.ideas.timer").read_text(encoding="utf-8")
    check("systemd unit sets WorkingDirectory=/ and timer=900",
          ("WorkingDirectory=/" in svc, 'DISCORD_RIG_SCHEDULED=1' in svc, "OnUnitActiveSec=900" in tmr), (True, True, True))
    check("systemd-launchctl install --check exits 0", run_cli(["install", "--check"], env)[0], 0)
    # Without SYSTEMCTL stub in moved HOME, jobguard refuses before any real launcher runs
    no_stub = dict(env)
    no_stub.pop("SYSTEMD_LAUNCHCTL_SYSTEMCTL")
    check("jobguard refuses unstubbed systemd-launchctl under moved HOME", run_cli(["install", "--unschedule"], no_stub)[0], 2)
    check("systemd-launchctl install --unschedule exits 0", run_cli(["install", "--unschedule"], env)[0], 0)


def _test_failure_logbook_and_report(T: Path, srv: stub.StubServer) -> None:
    c, env, inbox = ideas_case(T, "s5_fail", srv, [msg(1, "s5-logbook-idea", minute=1)])
    _write_install_stubs(c)
    senv = dict(env, DISCORD_RIG_SCHEDULED="1", PATH="%s:%s" % (c / "bin", env.get("PATH", "/usr/bin:/bin")))
    check("clean scheduled ideas files 0 issues", (run_cli(["ideas"], senv)[0], (c / "gh.issues").exists()), (0, False))
    os.chmod(inbox, 0o500)
    try:
        rc1, _, _ = run_cli(["ideas"], senv)
        rc2, _, _ = run_cli(["ideas"], senv)
    finally:
        os.chmod(inbox, 0o700)
    rows = [json.loads(ln) for ln in (c / "gh.issues").read_text(encoding="utf-8").splitlines() if ln.strip()]
    check("failed scheduled run opens 1 deduped bug issue", (rc1, rc2, len(rows)), (2, 2, 1))
    check("issue holds bug label, title, and exit code",
          (rows[0]["title"], rows[0]["label"], "exit 2" in rows[0]["body"]), ("Discord ideas intake failed", "bug", True))
    (c / "gh.issues").unlink()
    (c / "gh.mode").write_text("create_fail")
    os.chmod(inbox, 0o500)
    try:
        rc3, _, err3 = run_cli(["ideas"], senv)
    finally:
        os.chmod(inbox, 0o700)
    check("gh create failure warns without hiding exit 2", (rc3, "logbook issue create failed" in err3), (2, True))
    (c / "gh.mode").write_text("list_nonlist")
    os.chmod(inbox, 0o500)
    try:
        rc4, _, err4 = run_cli(["ideas"], senv)
    finally:
        os.chmod(inbox, 0o700)
    check("non-list gh issue list skips cleanly without crash",
          (rc4, "unexpected gh JSON" in err4, (c / "gh.issues").exists()), (2, True, False))
    (c / "gh.mode").unlink()
    # Pre-lock failure when last-run.json omits counts must still file cleanly without crashing
    sd_f = c / "state/discord-rig"
    lr_f = sd_f / "last-run.json"
    lr_f.write_text('{"at": "2026-12-05T01:00:00Z", "exit": 2}\n', encoding="utf-8")
    os.chmod(lr_f, 0o600)
    bot_f = c / "config/discord-rig/bot.json"
    raw_bot = bot_f.read_bytes()
    bot_f.unlink()
    try:
        rc5, _, _ = run_cli(["ideas"], senv)
    finally:
        bot_f.write_bytes(raw_bot)
        os.chmod(bot_f, 0o600)
    rows5 = [json.loads(ln) for ln in (c / "gh.issues").read_text(encoding="utf-8").splitlines() if ln.strip()] if (c / "gh.issues").exists() else []
    check("missing counts in last-run.json still reports failure cleanly",
          (rc5, len(rows5), "counts: none" in (rows5[0]["body"] if rows5 else "")), (2, 1, True))

    # ideas --report: empty state, then 7d p50/p90 + retained >7d row + last-run counts
    c_r, env_r, _ = ideas_case(T, "s5_rep", srv, [])
    has("empty ideas --report prints zero 7d", run_cli(["ideas", "--report"], env_r)[1], "7d (0 filed)")
    import datetime as _dt
    base = _dt.datetime.fromtimestamp(time.time(), _dt.timezone.utc).replace(microsecond=0)
    filed_map: dict[str, str] = {}
    for idx, lag_m in enumerate([2, 4, 6, 8, 10, 12, 14, 16, 18, 20]):
        sent_t = base - _dt.timedelta(days=1, minutes=lag_m)
        filed_t = sent_t + _dt.timedelta(minutes=lag_m)
        filed_map[snowflake(sent_t.strftime("%Y-%m-%dT%H:%M:%SZ"), idx + 1)] = filed_t.strftime("%Y-%m-%dT%H:%M:%SZ")
    old_sent = base - _dt.timedelta(days=10, minutes=30)
    filed_map[snowflake(old_sent.strftime("%Y-%m-%dT%H:%M:%SZ"), 99)] = (old_sent + _dt.timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sd = c_r / "state/discord-rig"
    sd.mkdir(parents=True, exist_ok=True)
    for fn, obj in (
        ("ideas.json", {"cursor": None, "dm": None, "filed": filed_map}),
        ("last-run.json", {"at": (base - _dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "exit": 0, "counts": {"idea": 10, "bot": 1}}),
    ):
        fp = sd / fn
        fp.write_text(json.dumps(obj) + "\n", encoding="utf-8")
        os.chmod(fp, 0o600)
    rc_rep, out_rep, _ = run_cli(["ideas", "--report"], env_r)
    check("ideas --report calculates 7d p50/p90, retained, and last-run counts",
          (rc_rep, "7d (10 filed): p50 10.0 min, p90 18.0 min, max 20.0 min" in out_rep,
           "retained (11 filed)" in out_rep, "exit 0 (bot=1, idea=10)" in out_rep), (0, True, True, True))
    (sd / "last-run.json").write_text(json.dumps({"at": (base - _dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                  "exit": 0, "counts": "bad"}) + "\n", encoding="utf-8")
    os.chmod(sd / "last-run.json", 0o600)
    rc_badc, out_badc, _ = run_cli(["ideas", "--report"], env_r)
    check("ideas --report tolerates missing or non-dict counts", (rc_badc, "exit 0 (none)" in out_badc), (0, True))


# ---------------------------------------------------------------- listed channels (S8)

AUTHOR_ID = "900000000000000301"
WEBHOOK_ID = "900000000000000302"
CHAN_TEXTS = ("plain-words-one", "reply-line-a", "reply-line-b", "bidiword", "copied-words-one",
              "their-words-one", "sealed-words-one", "later-words-one", "chan-forward-words", "filler-words",
              "tagged-words")
CHAN_HIDDEN = ("chan-author-name", "source-server-name", "system-chan-words", "dm-idea-words", "fwd-no-text-name")
FWD_TEXT = "forward-words-one"


def chan_msg(cid: str, seq: int, content: str, *, mtype: int = 0, copy: bool = False, minute: int = 0,
             **extra: Any) -> dict[str, Any]:
    iso = "2026-12-05T02:%02d:00Z" % minute
    author = ({"id": WEBHOOK_ID, "username": "source-server-name #news", "bot": True} if copy
              else {"id": AUTHOR_ID, "username": "chan-author-name", "flags": 0})
    row: dict[str, Any] = {"id": snowflake(iso, seq), "type": mtype, "channel_id": cid, "author": author,
                           "content": content, "timestamp": iso.replace("Z", ".000000+00:00"),
                           "edited_timestamp": None, "attachments": [], "embeds": [], "flags": 0}
    if copy:
        row.update(webhook_id=WEBHOOK_ID, flags=1 << 1)
    row.update(extra)
    return row


def forward(seq: int, text: str, minute: int, **snap: Any) -> dict[str, Any]:
    m = msg(seq, "", minute=minute, ref={"type": 1, "channel_id": stub.CH_OTHER, "message_id": "900000000000000888"})
    m["message_snapshots"] = [{"message": dict({"type": 0, "content": text, "timestamp": "2026-12-04T22:10:00.000000+00:00",
                                                "attachments": [], "embeds": []}, **snap)}]
    return m


def listed_fixture(T: Path, srv: stub.StubServer) -> tuple[Path, dict[str, str], Path]:
    import hashlib
    hdl = lambda cid: "group:" + hashlib.sha256(cid.encode()).hexdigest()[:12]  # noqa: E731
    c = T / "c_list"
    proj = c / "projects"
    conf_repo = proj / "sealrepo"
    make_git_repo(conf_repo)
    reg = {"repos": {"sealrepo": {}}, "scopes": {"qz-sealed": {"confidential": True, "repos": ["sealrepo"]}}}
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(reg) + "\n", encoding="utf-8")
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(proj) + "\n", encoding="utf-8")
    write_host(c, "watchbox")
    write_bot(c, paired_bot_doc())
    inbox = c / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    grp = lambda name, cid: {"name": name, "kind": "group", "scopes": ["public"], "handles": {"discord": hdl(cid)}}  # noqa: E731
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox",
                    "ideas": {"inbox": str(inbox)}}], [
        grp("Plain Chan", stub.CH_TEXT), grp("Copies Chan", stub.CH_COPIES), grp("Hidden Chan", stub.CH_HIDDEN),
        grp("Voice Chan", stub.CH_VOICE), grp("Their News", stub.CH_OTHER), grp("Nowhere Chan", "900000000000000999"),
        grp("History Chan", stub.CH_NOHIST),
        {"name": "Some Person", "scopes": ["public"], "handles": {"discord": "Some Person"}},
    ])
    (conf_repo / ".git/info/exclude").write_text(".regatta/\n", encoding="utf-8")
    sc_dir = conf_repo / ".regatta"
    sc_dir.mkdir(mode=0o700, exist_ok=True)
    os.chmod(sc_dir, 0o700)
    sealed = lambda name, cid, **kw: dict({"name": name, "kind": "group", "scopes": ["qz-sealed"],  # noqa: E731
                                           "handles": {"discord": hdl(cid)}}, **kw)
    sc_book = sc_dir / "comms.json"
    sc_book.write_text(json.dumps({"v": 1, "scope": "qz-sealed", "accounts": [], "contacts": [
        sealed("Sealed Yes", stub.CH_ROLE, admin_yes="2026-12-10"),
        sealed("Sealed No", "900000000000000998"),
        sealed("Sealed Bad", "900000000000000997", admin_yes="soon"),
    ]}) + "\n", encoding="utf-8")
    os.chmod(sc_book, 0o600)
    srv.state.reset()
    srv.state.mc_toggle = True
    srv.state.chan_messages[stub.CH_TEXT] = [
        chan_msg(stub.CH_TEXT, 1, CHAN_TEXTS[0], minute=1),
        chan_msg(stub.CH_TEXT, 2, CHAN_HIDDEN[2], mtype=7, minute=2),
        chan_msg(stub.CH_TEXT, 3, "", minute=3, attachments=[{"id": "900000000000000778", "filename": "a.png"}]),
        chan_msg(stub.CH_TEXT, 4, "%s\n%s" % CHAN_TEXTS[1:3], mtype=19, minute=4),
        chan_msg(stub.CH_TEXT, 5, "bidi\u202eword", minute=5),
    ]
    srv.state.chan_messages[stub.CH_COPIES] = [
        chan_msg(stub.CH_COPIES, 1, CHAN_TEXTS[4], copy=True, minute=1),
        chan_msg(stub.CH_COPIES, 2, "", minute=2, message_reference={"type": 1, "message_id": "900000000000000889"},
                 message_snapshots=[{"message": {"type": 0, "content": CHAN_TEXTS[8], "attachments": []}}]),
        chan_msg(stub.CH_COPIES, 3, CHAN_TEXTS[10] + "\U000E0049\U000E0067\u200b\ufeff\U000E0101\U000E0102\u3164"
                 " \u2764\ufe0f\ufe0f\ufe0f", minute=3),
    ]
    # 100 older messages and one newest: a first read takes the newest page and says the older ones stay unread
    srv.state.chan_messages[stub.CH_OTHER] = [chan_msg(stub.CH_OTHER, n, CHAN_TEXTS[9], minute=0) for n in range(1, 101)] + [
        chan_msg(stub.CH_OTHER, 1, CHAN_TEXTS[5], minute=1)]
    srv.state.chan_messages[stub.CH_ROLE] = [chan_msg(stub.CH_ROLE, 1, CHAN_TEXTS[6], minute=1)]
    srv.state.messages = [
        msg(30, "dm-idea-words", minute=30),
        forward(31, FWD_TEXT, 31),
        forward(32, "", 32, attachments=[{"id": "900000000000000779", "filename": "fwd-no-text-name.png"}]),
    ]
    env = base_env(c, srv.base, {"CLAUDE_REPOS_JSON": str(reg_p)})
    return c, env, conf_repo


def calls_to(srv: stub.StubServer, part: str) -> int:
    return sum(1 for x in srv.state.calls if part in x["path"])


def test_listed_channels(T: Path, srv: stub.StubServer) -> None:
    import hashlib
    c, env, conf_repo = listed_fixture(T, srv)

    rc_h, out_h, _ = run_cli(["handle", stub.CH_TEXT], env)
    check("handle prints group: and 12 hex of the id's SHA-256",
          (rc_h, out_h.strip()), (0, "group:" + hashlib.sha256(stub.CH_TEXT.encode()).hexdigest()[:12]))
    rc_hb, _, _ = run_cli(["handle", "general"], env)
    check("handle refuses what is no channel id", rc_hb, 2)

    rc, out, _ = run_cli(["chats"], env)
    rows = out.strip().splitlines()
    by = {r[7:].split(" — ")[0]: r for r in rows}  # "%-5s  " then the label
    check("chats exits 0 with one line a listed channel this caller sees", (rc, sorted(by)),
          (0, ["Copies Chan", "Hidden Chan", "History Chan", "Nowhere Chan", "Plain Chan", "Their News", "Voice Chan"]))
    has("chats: the owner's server reads", by["Plain Chan"], "reads  Plain Chan — the bot, in your server")
    has("chats: another's server reads, read only", by["Their News"], "reads  Their News — the bot, by invite: another's server, read only")
    has("chats: a channel hidden from the bot is left out of its server's list: owed, no road", by["Hidden Chan"],
        "owed   Hidden Chan — no road")
    has("chats: no road names View Channel", by["Hidden Chan"], "or give it View Channel on it")
    has("chats: View Channel without the history is owed", by["History Chan"],
        "owed   History Chan — the bot, in your server: the bot cannot read it")
    has("chats: a voice channel is owed", by["Voice Chan"], "not a text or announcement channel")
    has("chats: a handle on no road names the roads that would open it", by["Nowhere Chan"], "no road: no server the bot is in shows it")
    has("chats: a Follow is one of them", by["Nowhere Chan"], "Follow it into a channel of yours")
    check("chats reads its route list once, nothing more", (calls_to(srv, "/users/@me/guilds"), calls_to(srv, "/messages")), (1, 0))

    rc_ck, out_ck, _ = run_cli(["check"], env)
    ch_lines = out_ck.strip().splitlines()[8:]
    levels = {ln.split("channel ", 1)[1].split(":")[0]: ln.split()[0] for ln in ch_lines}
    check("check adds one line a listed channel, after the eight", (rc_ck, len(ch_lines)), (1, 7))
    check("check: reads ok, an owner's step owed, a fault FAIL", levels,
          {"Plain Chan": "ok", "Copies Chan": "ok", "Hidden Chan": "owed", "History Chan": "FAIL", "Voice Chan": "FAIL",
           "Their News": "ok", "Nowhere Chan": "owed"})

    srv.state.calls.clear()
    rc_r, out_r, _ = run_cli(["read", "Plain Chan"], env, texts=CHAN_TEXTS)
    tag = hashlib.sha256(AUTHOR_ID.encode()).hexdigest()[:6]
    check("read exits 0 with a header naming the label and the road", (rc_r, out_r.splitlines()[0]),
          (0, "== Plain Chan: 5 messages (the bot, in your server; times UTC)"))
    has("read prints the time, the author's tag and the text", out_r, "2026-12-05 02:01  %s  %s" % (tag, CHAN_TEXTS[0]))
    has("read indents a message's later lines", out_r, "%s\n%s%s" % (CHAN_TEXTS[1], " " * 26, CHAN_TEXTS[2]))
    check("read drops direction controls from others' text", ("bidiword" in out_r, "\u202e" in out_r), (True, False))
    has("read counts what it leaves", out_r, "left: 1 system, 1 without text")
    check("read reads one page after no cursor: the newest 100", calls_to(srv, "messages?limit=100"), 1)
    cur = c / "state/discord-rig/channels.json"
    cur_text = cur.read_text(encoding="utf-8")
    check("the cursor is 0600 and holds no channel id", (stat.S_IMODE(cur.stat().st_mode), stub.CH_TEXT in cur_text), (0o600, False))
    rc_r2, out_r2, _ = run_cli(["read", "Plain Chan"], env, texts=CHAN_TEXTS)
    check("a second read shows nothing new", (rc_r2, out_r2.splitlines()[0]), (0, "== Plain Chan: 0 messages (the bot, in your server; times UTC)"))
    srv.state.chan_messages[stub.CH_TEXT].append(chan_msg(stub.CH_TEXT, 6, CHAN_TEXTS[7], minute=6))
    _, out_r3, _ = run_cli(["read", "Plain Chan"], env, texts=CHAN_TEXTS)
    check("a later message reads after the cursor, alone", (out_r3.count(tag), CHAN_TEXTS[7] in out_r3, CHAN_TEXTS[0] in out_r3), (1, True, False))
    before = cur.read_text(encoding="utf-8")
    _, out_l, _ = run_cli(["read", "Plain Chan", "--last", "2"], env, texts=CHAN_TEXTS)
    check("--last 2 shows the newest two and leaves the cursor", (out_l.count(tag), cur.read_text(encoding="utf-8") == before), (2, True))

    _, out_cp, _ = run_cli(["read", "Copies Chan"], env, texts=CHAN_TEXTS)
    has("a followed copy reads marked a copy", out_cp, "(copy) %s" % CHAN_TEXTS[4])
    has("a forward in a listed channel reads its snapshot, marked", out_cp, "(forward) %s" % CHAN_TEXTS[8])
    check("read drops hidden format characters (tag characters, zero-width, BOM)",
          (CHAN_TEXTS[10] in out_cp, any(ch in out_cp for ch in "\U000E0049\U000E0067\u200b\ufeff")), (True, False))
    check("read drops blank letters and selector runs, keeping one selector after an emoji",
          (any(ch in out_cp for ch in "\U000E0101\U000E0102\u3164"), "\u2764\ufe0f" in out_cp, "\ufe0f\ufe0f" in out_cp),
          (False, True, False))
    rc_th, out_th, _ = run_cli(["read", "Their News"], env, texts=CHAN_TEXTS)
    check("another's server reads, read only", (rc_th, CHAN_TEXTS[5] in out_th, "another's server, read only" in out_th), (0, True, True))
    check("a first full read takes the newest 100, says the older stay unread, promises nothing more",
          (out_th.splitlines()[0].startswith("== Their News: 100 messages"), "first read: the newest 100; older ones stay unread" in out_th,
           "more waiting" in out_th), (True, True, False))
    _, out_th2, _ = run_cli(["read", "Their News"], env, texts=CHAN_TEXTS)
    check("the read after it starts at the newest, as it said", ("Their News: 0 messages" in out_th2, "more waiting" in out_th2), (True, False))

    # The cursors' read-modify-write waits on the lock, and a read that fetched earlier never moves a cursor back:
    # while one read waits, another session's later cursor is written; the waiting read keeps it
    import fcntl
    srv.state.chan_messages[stub.CH_TEXT].append(chan_msg(stub.CH_TEXT, 7, CHAN_TEXTS[7], minute=7))
    plain_key = hashlib.sha256(stub.CH_TEXT.encode()).hexdigest()[:12]
    held = json.loads(cur.read_text(encoding="utf-8"))
    lock_fd = os.open(str(c / "state/discord-rig/.channels.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(lock_fd, fcntl.LOCK_EX)
    srv.state.calls.clear()
    waiter = subprocess.Popen([sys.executable, str(TOOL), "read", "Plain Chan"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, env=env, cwd=str(ROOT))
    deadline = time.time() + 60
    while time.time() < deadline and waiter.poll() is None and not calls_to(srv, "/channels/%s/messages" % stub.CH_TEXT):
        time.sleep(0.05)
    time.sleep(0.5)  # from the waiter's message fetch: its next step is the lock
    still = waiter.poll() is None
    unmoved = json.loads(cur.read_text(encoding="utf-8")) == held
    later = chan_msg(stub.CH_TEXT, 9, "", minute=9)["id"]
    held["cursors"][plain_key] = later
    cur.write_text(json.dumps(held), encoding="utf-8")
    fcntl.flock(lock_fd, fcntl.LOCK_UN)
    os.close(lock_fd)
    w_out, w_err = waiter.communicate(timeout=30)
    all_outputs.append((w_out + "\n" + w_err).replace(CHAN_TEXTS[7], ""))
    keys = json.loads(cur.read_text(encoding="utf-8"))["cursors"]
    check("a read waits for the cursors' lock after its fetch, writing nothing meanwhile",
          (still, unmoved, waiter.returncode, CHAN_TEXTS[7] in w_out), (True, True, 0, True))
    check("a read that fetched earlier never moves a later cursor back, and keeps the others",
          (keys.get(plain_key) == later, len(keys) >= 3), (True, True))
    for label, why in (("Hidden Chan", "no road"), ("History Chan", "cannot read it"), ("Voice Chan", "not a text"),
                       ("Nowhere Chan", "no road")):
        rc_x, _, err_x = run_cli(["read", label], env)
        check("read refuses %s (%s)" % (label, why), (rc_x, why in err_x), (2, True))
    srv.state.calls.clear()
    rc_un, _, err_un = run_cli(["read", "Unlisted Thing"], env)
    check("read refuses a channel not listed, with no call", (rc_un, "no listed channel" in err_un, len(srv.state.calls)), (2, True, 0))
    rc_pe, _, err_pe = run_cli(["read", "Some Person"], env)
    check("a person contact is no listed channel", (rc_pe, "no listed channel" in err_pe), (2, True))
    for bad in (["read"], ["read", "Plain Chan", "--forwarded"], ["read", "Plain Chan", "--last", "0"]):
        check("read refuses %s" % (" ".join(bad[1:]) or "nothing named"), run_cli(bad, env)[0], 2)

    # A confidential scope's entry: with a yes it reads, with none it is owed and never looked for, unreadable closed
    _, out_cf, _ = run_cli(["chats"], env, cwd=conf_repo)
    has("chats inside the scope: a yes reads (a role overwrite opens it)", out_cf, "reads  Sealed Yes — the bot, in your server")
    has("chats inside the scope: no yes is owed", out_cf, "owed   Sealed No — a confidential scope's entry reads only with admin_yes")
    check("chats inside the scope: an unreadable yes closes the entry", "Sealed Bad" in out_cf, False)
    _, out_open, _ = run_cli(["chats"], env)
    check("chats outside the scope lists none of its entries", "Sealed" in out_open, False)
    rc_sy, out_sy, _ = run_cli(["read", "Sealed Yes"], env, cwd=conf_repo, texts=CHAN_TEXTS)
    check("read inside the scope with a yes", (rc_sy, CHAN_TEXTS[6] in out_sy), (0, True))
    _, out_sy2, _ = run_cli(["read", "Sealed Yes"], env, cwd=conf_repo, texts=CHAN_TEXTS)
    sealed_key = hashlib.sha256(stub.CH_ROLE.encode()).hexdigest()[:12]
    check("a sealed channel keeps no cursor in shared state: each read is the newest page",
          (CHAN_TEXTS[6] in out_sy2, sealed_key in cur.read_text(encoding="utf-8")), (True, False))
    srv.state.calls.clear()
    rc_sn, _, err_sn = run_cli(["read", "Sealed No"], env, cwd=conf_repo)
    check("read with no yes refuses before any call", (rc_sn, "admin_yes" in err_sn, len(srv.state.calls)), (2, True, 0))
    rc_sb, _, err_sb = run_cli(["read", "Sealed Bad"], env, cwd=conf_repo)
    check("read of an unreadable yes names the book's closure", (rc_sb, "an admin_yes that is no date" in err_sb), (2, True))
    rc_so, _, _ = run_cli(["read", "Sealed Yes"], env)
    check("read of the scope's entry from outside it refuses", rc_so, 2)

    # The forward road: the owner's forwards, with and without text; ideas still leaves them
    _, out_f, _ = run_cli(["read", "--forwarded"], env, texts=(FWD_TEXT,))
    has("read --forwarded prints a forward's snapshot text, written when", out_f, "forward (written 2026-12-04 22:10)  %s" % FWD_TEXT)
    has("read --forwarded counts a forward with no text", out_f, "== forwarded into the bot's DM: 2 forwards")
    has("read --forwarded leaves the one with no text", out_f, "left: 1 without text")
    _, out_f2, _ = run_cli(["read", "--forwarded"], env, texts=(FWD_TEXT,))
    has("read --forwarded again shows none: its own cursor", out_f2, ": 0 forwards")
    rc_i, out_i, _ = run_cli(["ideas"], env)
    check("ideas files the owner's idea and leaves both forwards", (rc_i, sorted(p.name for p in (c / "inbox").iterdir())),
          (0, ["discord-%s.md" % srv.state.messages[0]["id"]]))
    has("ideas counts the forwards it left", out_i, "2 forward")

    # The bot not in their server: owed, the road named
    srv.state.bot_guilds = [stub.G_OWN]
    _, out_gone, _ = run_cli(["chats"], env)
    has("the bot gone from another's server: no road", out_gone, "owed   Their News — no road")
    _, out_gc, _ = run_cli(["check"], env)
    has("check: the bot gone is owed", out_gc, "owed  channel Their News: no road")
    srv.state.bot_guilds = [stub.G_OWN, stub.G_OTHER]

    # The toggle off: chats owes it, check fails it, read refuses before any message call
    srv.state.mc_toggle = False
    _, out_t, _ = run_cli(["chats"], env)
    has("toggle off: chats owes it", out_t, "owed   Plain Chan — the bot, in your server: the Message Content toggle is off")
    _, out_tc, _ = run_cli(["check"], env)
    has("toggle off: check fails each channel that would read", out_tc, "FAIL  channel Plain Chan: the bot, in your server: the Message Content toggle is off")
    srv.state.calls.clear()
    rc_t, _, err_t = run_cli(["read", "Plain Chan"], env)
    check("toggle off: read refuses with no message call", (rc_t, "toggle is off" in err_t, calls_to(srv, "/messages")), (2, True, 0))
    # A real bot read a forward's text as empty with the toggle off (S1's probe, 2026-12-13): no cursor moves
    cur_before = cur.read_text(encoding="utf-8") if cur.exists() else ""
    rc_tf, _, err_tf = run_cli(["read", "--forwarded", "--last", "5"], env)
    rc_tf2, _, _ = run_cli(["read", "--forwarded"], env)
    check("toggle off: read --forwarded refuses before any message call, cursor kept",
          (rc_tf, rc_tf2, "toggle is off" in err_tf, calls_to(srv, "/messages"),
           (cur.read_text(encoding="utf-8") if cur.exists() else "") == cur_before), (2, 2, True, 0, True))
    srv.state.mc_toggle = True

    # A 401 at check's DM line ends the run's calls: the channel lines skip, no server walk
    srv.state.fail_routes = {"/users/@me/channels": (0, 401)}
    srv.state.route_calls.clear()
    srv.state.calls.clear()
    _, out_dm401, _ = run_cli(["check"], env)
    check("check after a 401 at the DM line walks no server",
          ("owed  channel Plain Chan: skipped after 401" in out_dm401, calls_to(srv, "/users/@me/guilds")), (True, 0))
    write_bot(c, paired_bot_doc())
    # the same where the latch cannot be written (its path a folder): the run itself remembers the 401
    latch = c / "state/discord-rig/auth-failed.json"
    latch.unlink()
    latch.mkdir()
    srv.state.calls.clear()
    _, out_nl, err_nl = run_cli(["check"], env)
    check("a 401 at the DM line with no latch written still walks no server",
          ("could not record 401 stop" in err_nl, "skipped after 401" in out_nl, calls_to(srv, "/users/@me/guilds")), (True, True, 0))
    latch.rmdir()
    srv.state.fail_routes = {}
    write_bot(c, paired_bot_doc())

    # A 429: the wait printed, not retried; a 401: the run ends, latched until bot set
    srv.state.calls.clear()
    srv.state.route_calls.clear()
    srv.state.fail_routes = {"/users/@me/guilds": (0, 429)}
    rc_429, _, err_429 = run_cli(["chats"], env)
    check("429: chats exits 2, the wait printed, one call", (rc_429, "wait 1.5s" in err_429, calls_to(srv, "/users/@me/guilds")), (2, True, 1))
    _, out_c429, _ = run_cli(["check"], env)
    has("429: check fails the channel lines", out_c429, "FAIL  channel Plain Chan: Discord rate limited the bot's servers (429)")
    srv.state.fail_routes = {"/guilds/{id}/channels": (0, 401)}
    srv.state.route_calls.clear()
    rc_401, _, err_401 = run_cli(["read", "Plain Chan"], env)
    check("401: read ends, says bot set", (rc_401, "bot set" in err_401), (2, True))
    srv.state.fail_routes = {}
    srv.state.calls.clear()
    rc_l401, _, _ = run_cli(["chats"], env)
    check("401: the latch holds, chats calls nothing", (rc_l401, len(srv.state.calls)), (2, 0))
    write_bot(c, paired_bot_doc())


SEND_TO_CANARY = "channel-canary-words"
SIG = "🤖 sent by an agent"


def post_calls(srv: stub.StubServer) -> int:
    return sum(1 for x in srv.state.calls if x["method"] == "POST" and "/messages" in x["path"])


def test_send_to(T: Path, srv: stub.StubServer) -> None:
    import hashlib
    hdl = lambda cid: "group:" + hashlib.sha256(cid.encode()).hexdigest()[:12]  # noqa: E731
    c = T / "c_sendto"
    proj = c / "projects"
    conf_repo, mixed_repo = proj / "sealrepo", proj / "mixrepo"
    make_git_repo(conf_repo)
    make_git_repo(mixed_repo)
    reg = {
        "repos": {"sealrepo": {}, "mixrepo": {}},
        "scopes": {
            "qz-sealed": {"confidential": True, "repos": ["sealrepo", "mixrepo"]},
            "qz-sealed-two": {"confidential": True, "repos": ["mixrepo"]},
        },
    }
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(reg) + "\n", encoding="utf-8")
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(proj) + "\n", encoding="utf-8")
    write_host(c, "otherbox")
    write_bot(c, paired_bot_doc())
    grp = lambda name, cid, **kw: dict(  # noqa: E731
        {"name": name, "kind": "group", "scopes": ["public"], "handles": {"discord": hdl(cid)}}, **kw)
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 2}], [
        grp("Plain Chan", stub.CH_TEXT, send="auto"),
        grp("Confirm Chan", stub.CH_COPIES),
        grp("Their News", stub.CH_OTHER, send="auto"),
        grp("Hidden Chan", stub.CH_HIDDEN, send="auto"),
        grp("Voice Chan", stub.CH_VOICE, send="auto"),
        grp("Nowhere Chan", "900000000000000999", send="auto"),
        grp("Bad Chan", stub.CH_NOHIST, send="auto", admin_yes="soon"),
        {"name": "Some Person", "scopes": ["public"], "send": "auto", "handles": {"discord": "Some Person"}},
    ])
    u_env = base_env(c, srv.base, {"CLAUDE_REPOS_JSON": str(reg_p), "REGATTA_UNATTENDED": "1"})
    a_env = base_env(c, srv.base, {"CLAUDE_REPOS_JSON": str(reg_p), "CLAUDE_CODE_SESSION_ATTENDED": "1"})
    srv.state.reset()

    # Refusals before any Discord call: unlisted, closed, person, --to self, multi, conf/mixed, confirm, length, blank
    for label, args, env_x, cwd_x, want in (
        ("unlisted channel", ["send", "--to", "Unlisted Chan", SEND_TO_CANARY], u_env, None, "no listed channel"),
        ("closed book entry", ["send", "--to", "Bad Chan", SEND_TO_CANARY], u_env, None, "admin_yes"),
        ("person contact", ["send", "--to", "Some Person", SEND_TO_CANARY], u_env, None, "group contact"),
        ("--to self spoof", ["send", "--to", "self", SEND_TO_CANARY], u_env, None, "no listed channel"),
        ("multi-target semicolon", ["send", "--to", "Plain Chan; Confirm Chan", SEND_TO_CANARY], u_env, None, "no listed channel"),
        ("confidential caller", ["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env, conf_repo, "read only"),
        ("mixed caller", ["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env, mixed_repo, "read only"),
        ("unattended confirm", ["send", "--to", "Confirm Chan", SEND_TO_CANARY], u_env, None, "confirm on a messenger"),
        ("2001 ASCII too long", ["send", "--to", "Plain Chan", "a" * 2001], u_env, None, "2000 limit"),
        ("1001 emoji too long", ["send", "--to", "Plain Chan", "\U0001F600" * 1001], u_env, None, "2000 limit"),
        ("1000 emoji signed over 2000", ["send", "--to", "Plain Chan", "\U0001F600" * 1000], u_env, None, "2000 limit"),
        ("blank text", ["send", "--to", "Plain Chan", "   "], u_env, None, "nothing to send"),
    ):
        rc_x, _, err_x = run_cli(args, env_x, cwd=cwd_x)
        check("send --to %s refuses with 0 calls" % label, (rc_x, want in err_x, len(srv.state.calls)), (2, True, 0))
    check("pre-call refusals write no sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # Another's server (even with SEND_MESSAGES!), hidden, nowhere, voice, and live owner_id transfer: 0 POSTs
    for label, chan, want in (
        ("another's server", "Their News", "owner does not run"),
        ("hidden channel", "Hidden Chan", "no road"),
        ("nowhere channel", "Nowhere Chan", "no road"),
        ("voice channel", "Voice Chan", "not a text"),
    ):
        srv.state.calls.clear()
        rc_x, _, err_x = run_cli(["send", "--to", chan, SEND_TO_CANARY], u_env)
        check("send --to %s refuses with 0 POSTs" % label, (rc_x, want in err_x, post_calls(srv)), (2, True, 0))
    rc_dr_o, _, err_dr_o = run_cli(["send", "--to", "Their News", SEND_TO_CANARY, "--dry-run"], u_env)
    check("send --to --dry-run on another's server refuses", (rc_dr_o, "owner does not run" in err_dr_o), (2, True))
    srv.state.guilds[stub.G_OWN]["owner_id"] = stub.OTHER_OWNER_ID
    srv.state.calls.clear()
    rc_tr, _, err_tr = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], u_env)
    check("live owner_id change refuses at send time with 0 POSTs", (rc_tr, "owner does not run" in err_tr, post_calls(srv)), (2, True, 0))
    srv.state.guilds[stub.G_OWN]["owner_id"] = stub.OWNER_ID
    check("server/type refusals write no sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # --dry-run on owner's channel: exit 0, 0 POSTs, no sends.jsonl
    srv.state.calls.clear()
    rc_dr, out_dr, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY, "--dry-run"], u_env)
    check("send --to --dry-run exits 0 with 0 POSTs", (rc_dr, "would send to Plain Chan" in out_dr, post_calls(srv)), (0, True, 0))
    check("send --to --dry-run writes no sends.jsonl", (c / "state/discord-rig/sends.jsonl").exists(), False)

    # Attended send --to confirm channel exits 0, proves payload, does not mark DM proved in check line 6
    srv.state.calls.clear()
    rc_att, out_att, _ = run_cli(["send", "--to", "Confirm Chan", SEND_TO_CANARY], a_env)
    post = [x for x in srv.state.calls if x["method"] == "POST"][-1]
    body = post["body"]
    check("attended send --to confirm channel exits 0", (rc_att, "sent to Confirm Chan: proved" in out_att), (0, True))
    check("send --to body has nonce, enforce_nonce and empty allowed_mentions",
          (body.get("enforce_nonce"), 1 <= len(str(body.get("nonce", ""))) <= 25, body.get("allowed_mentions")),
          (True, True, {"parse": []}))
    check("send --to stored in target channel with robot signature",
          srv.state.chan_messages[stub.CH_COPIES][-1]["content"], SEND_TO_CANARY + "\n\n" + SIG)
    _, out_ck, _ = run_cli(["check"], a_env)
    has("channel send alone leaves check line 6 owed (DM unproved)", out_ck.splitlines()[5], "owed  dm: opens, no send proved yet")

    # Shared daily cap (cap=2): unattended send --to (exact 2000 UTF-16 signed) + unattended send --self -> 3rd hits cap
    exact_signed = "\U0001F600" * 989 + "a"
    rc_u1, _, _ = run_cli(["send", "--to", "Plain Chan", exact_signed], u_env)
    rc_u2, _, _ = run_cli(["send", "--self", SEND_TO_CANARY], u_env)
    srv.state.calls.clear()
    rc_u3, _, err_u3 = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], u_env)
    check("shared cap: 2 unattended sends pass, 3rd refuses with 0 calls",
          (rc_u1, rc_u2, rc_u3, "confirm on a messenger" in err_u3, len(srv.state.calls)), (0, 0, 2, True, 0))
    check("send --self stays unsigned", srv.state.messages[-1]["content"], SEND_TO_CANARY)
    rc_a2, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("attended send --to at cap succeeds on owner's word", rc_a2, 0)
    sf = c / "state/discord-rig/sends.jsonl"
    rows = [json.loads(x) for x in sf.read_text(encoding="utf-8").splitlines() if x.strip()]
    check("sends.jsonl records channel vs self targets", [r.get("target") for r in rows], ["channel", "channel", "self", "channel"])

    # 403 missing permission on POST -> exit 2, 1 POST, does not break check line 6 (DM proved)
    srv.state.calls.clear()
    srv.state.chan_no_send.add(stub.CH_TEXT)
    rc_403, _, err_403 = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("403 missing permission exits 2 with 1 POST", (rc_403, "50013" in err_403, post_calls(srv)), (2, True, 1))
    _, out_ck2, _ = run_cli(["check"], a_env)
    has("403 on channel send leaves check line 6 DM proof ok", out_ck2.splitlines()[5], "ok    dm: opens and last send proved")
    srv.state.chan_no_send.clear()

    # Mismatched copy and server errors -> exit 3, 1 POST (never retried)
    for mode in ("alter-text", "wrong-channel", "wrong-author", "500", "hang-up"):
        srv.state.send_mode = mode
        srv.state.calls.clear()
        rc_m, out_m, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
        check("send --to %s exits 3 with 1 POST" % mode, (rc_m, post_calls(srv)), (3, 1))
        if mode == "alter-text":
            has("send --to alter-text names channel mismatch", out_m, "does not match text, channel and bot author")
    srv.state.send_mode = "ok"

    # 429 at POST and at guild walk -> exit 2, wait printed, 1 call; 401 at POST -> latches
    srv.state.fail_routes = {"/channels/{id}/messages": (0, 429)}
    srv.state.route_calls.clear()
    srv.state.calls.clear()
    rc_429, _, err_429 = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("send --to 429 at POST exits 2 with wait and 1 POST", (rc_429, "1.5s" in err_429, post_calls(srv)), (2, True, 1))
    srv.state.fail_routes = {"/users/@me/guilds": (0, 429)}
    srv.state.route_calls.clear()
    srv.state.calls.clear()
    rc_g429, _, err_g429 = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("send --to 429 at guild walk exits 2 with 0 POSTs", (rc_g429, "1.5s" in err_g429, post_calls(srv)), (2, True, 0))
    srv.state.fail_routes = {"/channels/{id}/messages": (0, 401)}
    srv.state.route_calls.clear()
    srv.state.calls.clear()
    rc_401, _, err_401 = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("send --to 401 at POST exits 2 and says bot set", (rc_401, "bot set" in err_401), (2, True))
    srv.state.fail_routes = {}
    srv.state.calls.clear()
    rc_401_2, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], a_env)
    check("401 latch stops next send --to with 0 calls", (rc_401_2, len(srv.state.calls)), (2, 0))


def test_robot_signature(T: Path, srv: stub.StubServer) -> None:
    import hashlib
    hdl = lambda cid: "group:" + hashlib.sha256(cid.encode()).hexdigest()[:12]  # noqa: E731
    c = T / "c_sig"
    proj = c / "projects"
    house_repo = proj / "houserepo"
    make_git_repo(house_repo)
    reg = {
        "repos": {"houserepo": {}},
        "scopes": {"hearth": {"confidential": False, "repos": ["houserepo", "household"]}},
    }
    reg_p = c / "config/wharf/repos.json"
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(reg) + "\n", encoding="utf-8")
    (c / "config/regatta").mkdir(parents=True, exist_ok=True)
    (c / "config/regatta/projects").write_text(str(proj) + "\n", encoding="utf-8")
    write_host(c, "otherbox")
    write_bot(c, paired_bot_doc())
    write_book(c, [{"id": "discord", "rig": "discord", "scopes": ["public"], "watch": "watchbox", "cap": 20}], [
        {"name": "Plain Chan", "kind": "group", "scopes": ["public"], "send": "auto",
         "handles": {"discord": hdl(stub.CH_TEXT)}},
    ])
    env = base_env(c, srv.base, {"CLAUDE_REPOS_JSON": str(reg_p), "REGATTA_UNATTENDED": "1"})
    srv.state.reset()

    def last_sent() -> str:
        return str(srv.state.chan_messages[stub.CH_TEXT][-1]["content"])

    # Already ending in the signature -> not signed twice
    rc_idem, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY + "\n\n" + SIG], env, cwd=T)
    check("send --to already ending in signature is not signed twice", (rc_idem, last_sent()),
          (0, SEND_TO_CANARY + "\n\n" + SIG))

    # No per-message opt-out: --unsigned is no flag (the owner's rule allows only an empty comms/signature)
    rc_un, _, _ = run_cli(["send", "--to", "Plain Chan", "bare", "--unsigned"], env, cwd=T)
    check("send --to --unsigned is refused as an unknown flag", rc_un, 2)

    # Household caller sends unsigned by public registry rule
    rc_hh, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], env, cwd=house_repo)
    check("household caller sends unsigned by public registry rule", (rc_hh, last_sent()), (0, SEND_TO_CANARY))

    # Overlay config (one word per line): household unsigned, signoffs left alone, non-household signs @acct-robot
    comms_cfg = c / "config/comms"
    (comms_cfg / "signature").write_text("🤖\n@acct-robot\n", encoding="utf-8")
    (comms_cfg / "signature-unsigned").write_text("hearth\n", encoding="utf-8")
    (comms_cfg / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n", encoding="utf-8")
    rc_ho, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], env, cwd=house_repo)
    check("household caller sends unsigned with overlay config", (rc_ho, last_sent()), (0, SEND_TO_CANARY))
    rc_so, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY + "\n\n🎵 bot-loop · AI"], env, cwd=T)
    check("configured comms/signoffs marker is not signed over", (rc_so, last_sent()),
          (0, SEND_TO_CANARY + "\n\n🎵 bot-loop · AI"))
    rc_wk, _, _ = run_cli(["send", "--to", "Plain Chan", SEND_TO_CANARY], env, cwd=T)
    check("outside household, configured handle signs on Discord", (rc_wk, last_sent()),
          (0, SEND_TO_CANARY + "\n\n🤖 @acct-robot"))


def test_g4_no_leaks(T: Path) -> None:
    forbidden = [
        stub.BOT_CRED, stub.USR_CRED, BAD_CRED,
        "rigbot_ex", "owner_ex", "team-example",
        stub.OWNER_ID, stub.DM_ID, stub.PSEUDO_ID,
        CANARY, SEND_TO_CANARY, "watchbox", "otherbox", "qz-sealed", "qz-sealed-two",
        *IDEA_TEXTS, *LEFT_TEXTS, "before-pairing-words", "page-idea-", "full-idea-", "rate-idea-", "cut-idea-",
        "own-note-words", "clash-", "receipt-less-words", "kettle-idea-edited", "pre-pair-words", "post-pair-words",
        "last-fail-words", "s5-idea-note", "s5-sysd-idea", "s5-logbook-idea",
        *stub.GUILD_NAMES, *stub.CHANNEL_NAMES, "rigbot-role", *CHAN_TEXTS, *CHAN_HIDDEN, FWD_TEXT,
        stub.G_OWN, stub.G_OTHER, stub.CH_TEXT, stub.CH_COPIES, stub.CH_HIDDEN, stub.CH_ROLE, stub.CH_VOICE, stub.CH_NOHIST,
        stub.CH_OTHER, AUTHOR_ID, WEBHOOK_ID,
    ]
    joined = "\n".join(all_outputs)
    for word in forbidden:
        check("G4 output holds no %s" % word, word in joined, False)
    # State files, plists, unit files, and logbook stub issues across every case dir must hold no forbidden values
    state_blob = ""
    for p in T.rglob("*"):
        if p.is_file() and not p.is_symlink() and (
            p.name in ("sends.jsonl", "auth-failed.json", "ideas.json", "last-run.json", "gh.issues", "channels.json")
            or p.suffix in (".plist", ".service", ".timer")
        ):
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
        test_bot_set_from_vault(T, srv)
        test_check_eight_lines(T, srv)
        test_send_self(T, srv)
        test_send_cap_counts(T, srv)
        test_scopes_and_send_failures(T, srv)
        test_ideas_gate(T, srv)
        test_ideas_kinds(T, srv)
        test_ideas_pages(T, srv)
        test_ideas_cuts(T, srv)
        _test_install_and_scope(T, srv)
        _test_book_on_drive(T, srv)
        _test_refusal_on_record(T, srv)
        _test_systemd_launchctl(T, srv)
        _test_failure_logbook_and_report(T, srv)
        test_listed_channels(T, srv)
        test_send_to(T, srv)
        test_robot_signature(T, srv)
        test_g4_no_leaks(T)
    print("\ndiscord-rig: %d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
