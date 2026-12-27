#!/usr/bin/env python3
"""Screen socket fitting, overlap guards, log contract, impossible dirs, and real two-screen cases
for screen-socket-path S1 (docs/screen-socket-path-2026-12-25.md).

    python3 modules/wharf-runs/tests/screen_socket_cases.py BIN_DIR SCRATCH_DIR   (test_dispatch.sh runs it)
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402

BIN = Path(sys.argv[1]).resolve()
own_config.own(sys.argv[2], "test_dispatch.sh")   # before any write: run alone it would take the caller's config dir

fails = 0


def check(name, got, want):
    global fails
    if got == want:
        print("  ok   " + name)
        return
    fails += 1
    print("  FAIL %s:\n         got  %r\n         want %r" % (name, got, want))


def load_mod(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def mk_short_dir(prefix):
    parent = "/tmp" if os.path.isdir("/tmp") and os.access("/tmp", os.W_OK) else None
    return tempfile.mkdtemp(prefix=prefix, dir=parent)


def seed_trust(home_dir, repo_path):
    """Explicitly trust REPO_PATH in moved HOME and verify via dispatch-rc trusted."""
    rp = os.path.realpath(str(repo_path))
    cj = Path(home_dir) / ".claude.json"
    data = json.loads(cj.read_text(encoding="utf-8")) if cj.exists() else {}
    projs = data.setdefault("projects", {})
    projs[rp] = {"hasTrustDialogAccepted": True, "hasClaudeMdExternalIncludesApproved": False,
                 "hasClaudeMdExternalIncludesWarningShown": True}
    cj.write_text(json.dumps(data), encoding="utf-8")
    r = subprocess.run([sys.executable, str(BIN / "dispatch-rc"), "trusted", rp],
                       env=dict(os.environ, HOME=str(home_dir)),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("trust setup failed for %s in %s: %s" % (rp, home_dir, r.stderr or r.stdout))


def make_env(base_dir, home_dir, cfg_dir, **extra):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("DISPATCH_", "CLAUDE_", "RUN_SEED_", "SKIPPER_", "HELM_", "AUTOFINISH_"))
           and k not in ("CLAUDECODE", "REGATTA_UNATTENDED", "WEEKLY_RUN", "XPC_SERVICE_NAME",
                         "ACCOUNTS_FILE", "ACCOUNT_NOW", "ACCOUNT_CLAUDE", "CODEX_SESSION_ID",
                         "CODEX_THREAD_ID", "AGY_SESSION_ID", "GEMINI_SESSION_ID", "REGATTA_WORKTREE",
                         "LC_ALL")}
    env.update(
        HOME=str(home_dir),
        REGATTA_CONFIG=str(cfg_dir),
        GIT_CONFIG_GLOBAL=str(base_dir / "gitconfig"),
        GIT_CONFIG_NOSYSTEM="1",
        LC_TIME="C",   # glibc en_US.UTF-8 date prints AM/PM, which plumb's DLOG_HEAD does not parse
        ACCOUNTS_FILE=str(base_dir / "no-accounts.json"),
        HEADROOM_SAMPLE="60 0 0",
        DISPATCH_HOST="buildbox",
        DISPATCH_DEFAULT_ON="",
        DISPATCH_POLL="0.2",
        DISPATCH_START_WAIT="2",
        DISPATCH_IDLE="600",
        DISPATCH_CLOSE_WAIT="0.2",
        BUILDERCOIN_PUBLISH="off",
    )
    env.update({k: str(v) for k, v in extra.items()})
    return env


def test_screen_name_unit(rc):
    print("screen_name: 107-byte Linux fit, Mac bypass, UTF-8, trailing slash, min/below-min, CLI")
    sd44 = "/var/cache/runner-work/caches/run-sd/screen1"
    check("fixture directory is 44 bytes", len(os.fsencode(sd44)), 44)
    n54 = "run-repo-" + "a" * 45   # 9 + 45 = 54 name bytes -> 44+1+7+1+54 = 107
    n55 = "run-repo-" + "a" * 46   # 55 name bytes -> 108
    n56 = "run-repo-" + "a" * 47   # 56 name bytes -> 109
    check("short name unchanged", rc.screen_name("run-repo-demo", sd44, limit=107), "run-repo-demo")
    check("54 name bytes (107 total) unchanged", rc.screen_name(n54, sd44, limit=107), n54)
    s55 = rc.screen_name(n55, sd44, limit=107)
    s56 = rc.screen_name(n56, sd44, limit=107)
    check("55 name bytes (108 total) shortened <= 107 with readable start and 8-hex",
          (s55 != n55, len(os.fsencode(sd44 + "/" + "9" * 7 + "." + s55)) <= 107,
           s55.startswith("run-repo-a"), bool(re.search(r"-[0-9a-f]{8}$", s55))),
          (True, True, True, True))
    check("56 name bytes (109 total) shortened <= 107 and distinct from 55",
          (s56 != n56, s56 != s55, len(os.fsencode(sd44 + "/" + "9" * 7 + "." + s56)) <= 107),
          (True, True, True))
    check("Mac bypass (limit=None) keeps 55/56 and impossible dir unchanged",
          (rc.screen_name(n55, sd44, limit=None) == n55,
           rc.screen_name(n56, "/" + "d" * 95, limit=None) == n56),
          (True, True))
    # multibyte directory and multibyte cut
    sd_mb = "/tmp/" + "\u00e9" * 20   # 5 + 40 = 45 bytes
    check("multibyte dir counts UTF-8 bytes",
          len(os.fsencode(sd_mb + "/" + "9" * 7 + "." + rc.screen_name(n54, sd_mb, limit=107))) <= 107
          and rc.screen_name(n54, sd_mb, limit=107) != n54, True)
    raw_mb = "run-repo-" + "\u00e9" * 30
    s_mb = rc.screen_name(raw_mb, sd44, limit=107)
    check("multibyte name cuts on character boundary within 107 bytes",
          (s_mb != raw_mb, len(os.fsencode(sd44 + "/" + "9" * 7 + "." + s_mb)) <= 107, s_mb.startswith("run-repo-")),
          (True, True, True))
    # trailing slash counted as passed
    check("trailing slash counted: 54-byte name shortens on 44-byte dir + '/'",
          rc.screen_name(n54, sd44 + "/", limit=107) != n54
          and len(os.fsencode(sd44 + "//" + "9" * 7 + "." + rc.screen_name(n54, sd44 + "/", limit=107))) <= 107, True)
    # fitting name checked BEFORE shortening minimum (avail=15 < 16)
    sd83 = "/" + "d" * 82   # 83 bytes -> avail = 107 - 83 - 9 = 15
    check("fitting name returned unchanged even when avail < 16",
          rc.screen_name("run-r-ok", sd83, limit=107), "run-r-ok")
    # exact minimum (avail=16) vs one byte below (avail=15)
    sd82 = "/" + "d" * 81   # 82 bytes -> avail = 16
    s_min = rc.screen_name("run-repo-overflow-topic", sd82, limit=107)
    s_ab = rc.screen_name("run-ab-overflow-topic", sd82, limit=107)
    check("minimum avail=16 shortens with run- + 3 chars + -8hex",
          (len(os.fsencode(s_min)) <= 16, s_min.startswith("run-rep-"),
           len(os.fsencode(s_ab)) <= 16, s_ab.startswith("run-ab")),
          (True, True, True, True))
    err_msg = ""
    try:
        rc.screen_name("run-repo-overflow-topic", sd83, limit=107)
    except ValueError as e:
        err_msg = str(e)
    check("avail=15 (one byte below min) refuses naming available and required bytes",
          ("15" in err_msg, "16" in err_msg), (True, True))
    # two topics alike for 60 chars
    p60 = "topic-" + "x" * 60
    t1 = rc.screen_name("run-repo-" + p60 + "-first", sd44, limit=107)
    t2 = rc.screen_name("run-repo-" + p60 + "-second", sd44, limit=107)
    check("two topics alike for 60 chars shorten distinctly <= 107 bytes",
          (t1 != t2, len(os.fsencode(sd44 + "/" + "9" * 7 + "." + t1)) <= 107,
           len(os.fsencode(sd44 + "/" + "9" * 7 + "." + t2)) <= 107),
          (True, True, True))
    # env overrides dropped
    with patch.dict(os.environ, {"DISPATCH_SCREEN_LIMIT": "0", "DISPATCH_SCREEN_PID_DIGITS": "2"}):
        check("old DISPATCH_SCREEN_LIMIT/PID_DIGITS env vars do not weaken protection",
              rc.screen_name(n55, sd44, limit=107), s55)
    # CLI drops override flags and prints one plain line on stderr
    r_bad = subprocess.run([sys.executable, str(BIN / "dispatch-rc"), "screen-name", n55, sd44, "--limit", "0"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True)
    check("CLI refuses dropped --limit flag", r_bad.returncode != 0, True)
    if sys.platform.startswith("linux"):
        r_ref = subprocess.run([sys.executable, str(BIN / "dispatch-rc"), "screen-name", "run-repo-overflow", sd83],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
        check("Linux CLI refusal exits 2 with empty stdout and one plain stderr line",
              (r_ref.returncode, r_ref.stdout, len(r_ref.stderr.strip().splitlines()), "15" in r_ref.stderr, "16" in r_ref.stderr),
              (2, "", 1, True, True))


def test_record_readers(rc, td):
    print("dispatch-rc readers: screen_target, command_text, status attach, screen_text, end")
    st_new = {"screen": "run-repo-very-long-topic", "screen_socket": "run-repo-ver-1a2b3c4d",
              "screen_pid": 5151, "screendir": str(td / "sd"), "runner": str(td / "run-repo-very-long-topic.sh")}
    st_leg_pid = {"screen": "run-repo-legacy", "screen_pid": 4242, "screendir": str(td / "sd")}
    st_leg_nopid = {"screen": "run-repo-legacy", "screendir": str(td / "sd")}
    check("screen_target prefers screen_socket and falls back to legacy screen with/without pid",
          (rc.screen_target(st_new), rc.screen_target(st_leg_pid), rc.screen_target(st_leg_nopid)),
          ("5151.run-repo-ver-1a2b3c4d", "4242.run-repo-legacy", "run-repo-legacy"))
    cmd_txt = rc.command_text(st_new, "run · very-long-topic · repo")
    check("command_text targets pid.screen_socket in closer and exec screen -x",
          ("5151.run-repo-ver-1a2b3c4d" in cmd_txt, "exec " in cmd_txt and " -x 5151.run-repo-ver-1a2b3c4d" in cmd_txt,
           "run-repo-very-long-topic" not in cmd_txt),
          (True, True, True))
    # screen_text and status() attach line
    stub = td / "scr-reader"
    stub.write_text("#!/bin/sh\necho \"$*\" >> '%s'\nfor a; do last=$a; done\n"
                    "case \"$*\" in *hardcopy*) echo 'ok-line' > \"$last\";; esac\nexit 0\n" % (td / "rc.calls"))
    stub.chmod(0o755)
    with patch.object(rc, "SCREEN", str(stub)):
        lines, why = rc.screen_text(st_new, str(td / "snap.txt"))
        check("screen_text hardcopy uses pid.screen_socket",
              (lines, why, "-S 5151.run-repo-ver-1a2b3c4d " in (td / "rc.calls").read_text()),
              (["ok-line"], None, True))
    # status() attach line for shortened, legacy+pid, legacy-no-pid
    runs_d = td / "runs"
    runs_d.mkdir(exist_ok=True)
    now = int(time.time())
    for fn, obj in [
        ("a.json", {"mode": "rc", "topic": "shortened", "repo": "/tmp/r", "session": "s1", "pid": os.getpid(),
                    "started": now, "screen": "run-r-long", "screen_socket": "run-r-lo-1a2b3c4d",
                    "screen_pid": 5151, "screendir": str(td / "sd")}),
        ("b.json", {"mode": "rc", "topic": "leg-pid", "repo": "/tmp/r", "session": "s2", "pid": os.getpid(),
                    "started": now, "screen": "run-r-leg", "screen_pid": 4242, "screendir": str(td / "sd")}),
        ("c.json", {"mode": "rc", "topic": "leg-nopid", "repo": "/tmp/r", "session": "s3", "pid": os.getpid(),
                    "started": now, "screen": "run-r-old", "screendir": str(td / "sd")}),
    ]:
        (runs_d / fn).write_text(json.dumps(obj))
    buf = io.StringIO()
    with patch.object(rc, "RUNS", str(runs_d)), patch.object(rc, "same", return_value=True), \
         patch.object(rc, "orphan", return_value=False), patch.object(rc, "session_record", return_value={"status": "busy"}), \
         patch.object(rc, "last_turn", return_value=now), redirect_stdout(buf):
        rc.status()
    sout = buf.getvalue()
    check("status attach line routes through screen_target for shortened and legacy records",
          ("screen -x 5151.run-r-lo-1a2b3c4d" in sout,
           "screen -x 4242.run-r-leg" in sout,
           "screen -x run-r-old" in sout),
          (True, True, True))


def test_screen_check_guards(rc, td):
    print("screen_check: literal dot, status dead, prefix sibling, quit-unique, over-limit overlap")
    sd = td / "sd-guard"
    sd.mkdir(mode=0o700)
    ls_file = td / "g.ls"
    calls_file = td / "g.calls"
    stub = td / "g-screen"
    stub.write_text("#!/bin/sh\necho \"$*\" >> '%s'\ncase \"$1\" in\n"
                    "  -ls) cat '%s' 2>/dev/null; [ -z \"$G_LS_ERR\" ] || echo \"$G_LS_ERR\" >&2; exit ${G_LS_RC:-1};;\n"
                    "  -wipe) echo WIPE >> '%s'; exit 0;;\n"
                    "  -S) exit 0;;\n"
                    "esac\n" % (calls_file, ls_file, calls_file))
    stub.chmod(0o755)
    with patch.object(rc, "SCREEN", str(stub)):
        # literal dot + nonzero -ls exit + prefix sibling + Dead in name vs Dead in status
        ls_file.write_text("\t4242.run-repo-fooXbar\t(Detached)\n\t4243.run-repo-foo-extra\t(Detached)\n"
                           "\t4244.run-repo-foo.bar\t(Dead ???)\n\t4245.run-repo-Dead\t(Detached)\n")
        check("literal dot and prefix sibling do not falsely match, dead status ignored",
              rc.screen_check("read", str(sd), ["run-repo-foo.bar", "run-repo-foo"], limit=107), (0, ""))
        check("live session whose name contains Dead is still detected",
              rc.screen_check("read", str(sd), ["run-repo-Dead"], limit=107), (3, "run-repo-Dead"))
        ls_file.write_text("\t4242.run-repo-foo.bar\t(Detached)\n")
        check("exact literal dot match occupies even when screen -ls exits 1",
              rc.screen_check("read", str(sd), ["run-repo-foo.bar"], limit=107), (3, "run-repo-foo.bar"))
        ls_file.write_text("\t4242.run-my repo-foo\t(12/26/26 01:00:00)\t(Detached)\n\t4243.run-old repo-foo (Dead ???)\n"
                           "\t4244.run-site (old)-foo\t(12/26/26 01:00:00)\t(Detached)\n\t4245.run-b (old)-foo (Detached)\n")
        check("  and its parenthesis", [rc.screen_check("read", str(sd), [n], limit=107)[0] for n in
                                         ("run-site (old)-foo", "run-b (old)-foo", "run-site", "run-b")], [3, 3, 0, 0])
        check("a repo folder's space stays in the listed name, and in the fitted one",
              (rc.screen_check("read", str(sd), ["run-my repo-foo"], limit=107), rc.screen_check("read", str(sd), ["run-my"], limit=107),
               rc.screen_check("read", str(sd), ["run-old repo-foo"], limit=107), rc.screen_name("run-my repo-foo", str(sd), limit=107)),
              ((3, "run-my repo-foo"), (0, ""), (0, ""), "run-my repo-foo"))
        # quit-unique: unique match beside prefix sibling vs ambiguous (2 matches) vs 0 matches
        calls_file.write_text("")
        ls_file.write_text("\t7777.run-repo-foo\t(Detached)\n\t8888.run-repo-foo-extra\t(Detached)\n")
        rc.screen_check("quit-unique", str(sd), ["run-repo-foo"], limit=107)
        check("quit-unique quits only unique exact pid.target, leaving prefix sibling alone",
              ("-S 7777.run-repo-foo -X quit" in calls_file.read_text(),
               "8888" not in calls_file.read_text()), (True, True))
        calls_file.write_text("")
        ls_file.write_text("\t7777.run-repo-foo\t(Detached)\n\t7778.run-repo-foo\t(Detached)\n")
        rc.screen_check("quit-unique", str(sd), ["run-repo-foo"], limit=107)
        check("quit-unique sends no quit when two exact sessions match",
              "-X quit" in calls_file.read_text(), False)
        # noise on stderr beside a listing that answers is no failure; beside one that says nothing it is
        noisy = []
        with patch.dict(os.environ, {"G_LS_ERR": "ld.so: object cannot be preloaded: ignored."}):
            for said in ("No Sockets found in %s.\n" % sd, "\t7777.run-repo-foo\t(Detached)\n", ""):
                ls_file.write_text(said)
                noisy.append(rc.screen_check("read", str(sd), ["run-repo-foo"], limit=107)[0])
        check("a warning on stderr: an empty folder is free, a listed run is live, and no answer is a failure", noisy, [0, 3, 4])
        # listing failure fails closed (exit 4)
        with patch.dict(os.environ, {"G_LS_RC": "2"}):
            check("screen -ls exit 2 returns failure (4)", rc.screen_check("read", str(sd), ["run-repo-foo"], limit=107)[0], 4)
            (sd / "7777.run-repo-foo").write_text("")
            calls_file.write_text("")
            check("  while quit-unique still finds its screen by the socket's own name, and says when it found none",
                  (rc.screen_check("quit-unique", str(sd), ["run-repo-foo"], limit=107), "-S 7777.run-repo-foo -X quit" in calls_file.read_text(),
                   rc.screen_check("quit-unique", str(sd), ["run-repo-fo"], limit=107)[0]), ((0, ""), True, 4))
            (sd / "7777.run-repo-foo").unlink()
        # a path of exactly 107 bytes may be a longer name that screen cut: its process says which
        cut = "run-repo-" + "c" * (107 - len(os.fsencode(str(sd))) - 7 - 9)
        (sd / ("99999." + cut)).write_text("")
        ls_file.write_text("\t99999.%s\t(Detached)\n" % cut)
        got = []
        for state in (("live", cut + "Z"), ("unknown", cut), ("live", cut), ("dead", cut)):
            calls_file.write_text("")
            with patch.object(rc, "_screen_pid", return_value=state):
                got.append((rc.screen_check("read", str(sd), [cut + "Z"], limit=107)[0], rc.screen_check("sweep", str(sd), ["run-x"], limit=107)[0],
                            "WIPE" in calls_file.read_text(), "-ls" in calls_file.read_text()))
        check("a cut 108-byte name: taken for its whole name, no -ls or -wipe while it runs or may; one that fits is listed as ever",
              got, [(3, 0, False, False), (3, 0, False, False), (0, 0, True, True), (0, 0, True, True)])
        (sd / ("99999." + cut)).unlink()
        # entries over 107 bytes, as another screen may leave them
        need_len = max(1, 108 - len(os.fsencode(str(sd))) - 1 - 6)   # "99999." = 6
        over_name = "run-repo-" + "z" * max(1, need_len - 9)
        over_ent = sd / ("99999." + over_name)
        over_ent.write_text("")
        ls_file.write_text("\t99999.%s\t(Dead ???)\n" % over_name)
        # 1) live screen PID: kept, occupied in read & sweep, NO -wipe!
        calls_file.write_text("")
        with patch.object(rc, "_screen_pid", return_value=("live", over_name)):
            r_read = rc.screen_check("read", str(sd), [over_name], limit=107)
            r_sweep = rc.screen_check("sweep", str(sd), [over_name], limit=107)
            r_other = rc.screen_check("sweep", str(sd), ["run-repo-other"], limit=107)
        check("over-limit live screen: kept, occupied for same topic, free for other, never wipes",
              (r_read, r_sweep, r_other, over_ent.exists(), "WIPE" in calls_file.read_text()),
              ((3, over_name), (3, over_name), (0, ""), True, False))
        # 2) unjudged PID: kept, occupied for same topic, never wipes
        calls_file.write_text("")
        with patch.object(rc, "_screen_pid", return_value=("unknown", over_name)):
            r_unk = rc.screen_check("sweep", str(sd), [over_name], limit=107)
        check("over-limit unjudged PID: kept, occupied, never wipes",
              (r_unk, over_ent.exists(), "WIPE" in calls_file.read_text()),
              ((3, over_name), True, False))
        # 3) dead PID (gone or reused by non-screen): read ignores (even if -ls says Unknown), sweep unlinks and wipes
        calls_file.write_text("")
        ls_file.write_text("\t99999.%s\t(Unknown)\n" % over_name)
        with patch.object(rc, "_screen_pid", return_value=("dead", over_name)):
            r_rd_dead = rc.screen_check("read", str(sd), [over_name], limit=107)
            r_sw_dead = rc.screen_check("sweep", str(sd), [over_name], limit=107)
        check("over-limit dead PID: read ignores Unknown, sweep unlinks entry and runs -wipe",
              (r_rd_dead, r_sw_dead, over_ent.exists(), "WIPE" in calls_file.read_text()),
              ((0, ""), (0, ""), False, True))
        # 4) the process behind a socket: this python is no screen, a blank ps says nothing, a reused pid is another's
        me, got = str(os.getpid()), [rc._screen_pid(str(os.getpid()), "run-a")[0]]
        for said in ("", "Ss screen SCREEN -U -dmS run-a b-c /bin/bash /x/y.sh\n", "Ss screen SCREEN -D -m -S run-z /bin/bash x\n",
                     "Ss screen SCREEN\n", "Z screen <defunct>\n"):
            with patch.object(rc.subprocess, "run", return_value=subprocess.CompletedProcess(["ps"], 0, said, "")):
                got.append(rc._screen_pid(me, "run-a"))
        check("a socket's process: live with its whole name, dead when no screen or another's, unknown when ps does not say",
              got, ["dead", ("unknown", "run-a"), ("live", "run-a b-c"), ("dead", "run-a"), ("unknown", "run-a"), ("dead", "run-a")])


def real_cut_screen(rc, screen, sd, env):
    """A run an older dispatch started one byte over: screen cuts its socket's name, and any listing would end it."""
    def start(name):
        subprocess.run([screen, "-U", "-dmS", name, "/bin/sleep", "30"], env=env, stdin=subprocess.DEVNULL, capture_output=True)
        time.sleep(0.3)
        return next((e.partition(".")[0] for e in os.listdir(sd) if os.fsencode(name).startswith(os.fsencode(e.partition(".")[2]))), "")
    pid = start("run-repo-probe")
    check("quit-unique ends a real screen", (rc.screen_check("quit-unique", str(sd), ["run-repo-probe"], limit=107)[0], bool(pid)), (0, True))
    room = 107 - len(os.fsencode(str(sd))) - len(pid) - 2 - 9
    names = ["run-repo-" + "o" * room + "Z"]
    if sys.platform.startswith("linux"):   # cut inside a character; macOS cuts no socket, and an old one has no C.UTF-8
        names.append("run-repo-" + "o" * (room - 1) + "\u00e9")
    for whole in names:
        guard_cut(rc, sd, whole, start(whole), pid)


def guard_cut(rc, sd, whole, old, pid):
    cut = os.fsdecode(os.fsencode(whole)[:-1])
    if len(old) != len(pid):
        print("  --   skipped: this screen made no cut socket, or the pids grew a digit")
        return
    said = [rc.screen_check(mode, str(sd), [name], limit=107) for mode, name in (("read", whole), ("sweep", whole), ("sweep", "run-repo-other"))]
    time.sleep(1.5)
    check("a real 108-byte run (…%s): its topic taken, another's free, and the run still alive after each guard" % ascii(whole[-1]),
          (said, rc._screen_pid(old, cut)), ([(3, whole), (3, whole), (0, "")], ("live", whole)))
    os.kill(int(old), 15)
    for _ in range(30):
        if rc._screen_pid(old, cut)[0] == "dead":
            break
        time.sleep(0.1)


def test_real_two_screens(rc):
    print("real screen: two long topics fitted <= 107 bytes survive -ls, -wipe, and ending the first")
    real_screen = shutil.which("screen")
    if not real_screen:
        print("  --   skipped: screen binary is not installed here")
        return
    root = Path(mk_short_dir("wr-2scr-"))
    # 44 bytes, about a login's own: screen refuses a -S argument over 80 symbols, which a shorter folder's names could pass
    sd = root / ("s" * max(1, 43 - len(os.fsencode(str(root)))))
    sd.mkdir(mode=0o700)
    env = dict(os.environ, SCREENDIR=str(sd))
    s1 = s2 = None
    try:
        with patch.object(rc, "SCREEN", real_screen):
            real_cut_screen(rc, real_screen, sd, env)
        # Make two raw names whose <sd>/<7-digit-pid>.<raw> exceeds 108 bytes, alike for 60 chars
        p60 = "topic-" + "x" * 60
        raw1 = "run-repo-" + p60 + "-alpha"
        raw2 = "run-repo-" + p60 + "-bravo"
        s1 = rc.screen_name(raw1, str(sd), limit=107)
        s2 = rc.screen_name(raw2, str(sd), limit=107)
        check("two long names fit <= 107 bytes and stay distinct",
              (s1 != raw1, s2 != raw2, s1 != s2,
               len(os.fsencode(str(sd) + "/" + "9" * 7 + "." + s1)) <= 107,
               len(os.fsencode(str(sd) + "/" + "9" * 7 + "." + s2)) <= 107),
              (True, True, True, True, True))
        r1 = subprocess.run([real_screen, "-U", "-dmS", s1, "/bin/sleep", "30"], env=env, stdin=subprocess.DEVNULL, capture_output=True)
        check("first real screen starts", r1.returncode, 0)
        time.sleep(0.2)
        with patch.object(rc, "SCREEN", real_screen):
            rows1 = rc._screen_ls(str(sd))
            hits1 = [p for p, n, dead in rows1 if not dead and n == s1]
            check("first real screen lists non-Dead", len(hits1), 1)
            # list and wipe as dispatch does, then start the second
            subprocess.run([real_screen, "-wipe"], env=env, stdin=subprocess.DEVNULL, capture_output=True)
            r2 = subprocess.run([real_screen, "-U", "-dmS", s2, "/bin/sleep", "30"], env=env, stdin=subprocess.DEVNULL, capture_output=True)
            check("second real screen starts after -wipe", r2.returncode, 0)
            time.sleep(0.2)
            rows2 = rc._screen_ls(str(sd))
            hits1b = [p for p, n, dead in rows2 if not dead and n == s1]
            hits2b = [p for p, n, dead in rows2 if not dead and n == s2]
            # prove both responsive via -X title
            ok1 = subprocess.run([real_screen, "-S", "%s.%s" % (hits1b[0], s1), "-X", "title", "ok1"],
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True).returncode if hits1b else 1
            ok2 = subprocess.run([real_screen, "-S", "%s.%s" % (hits2b[0], s2), "-X", "title", "ok2"],
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True).returncode if hits2b else 1
            check("both real screens survive side by side and respond",
                  (len(hits1b), len(hits2b), ok1, ok2), (1, 1, 0, 0))
            # end first, verify second survives and stays responsive
            subprocess.run([real_screen, "-S", "%s.%s" % (hits1b[0], s1), "-X", "quit"],
                           env=env, stdin=subprocess.DEVNULL, capture_output=True)
            for _ in range(25):
                rows3 = rc._screen_ls(str(sd))
                if not any(n == s1 for _, n, _ in rows3):
                    break
                time.sleep(0.1)
            hits1c = [p for p, n, dead in rows3 if not dead and n == s1]
            hits2c = [p for p, n, dead in rows3 if not dead and n == s2]
            ok2c = subprocess.run([real_screen, "-S", "%s.%s" % (hits2c[0], s2), "-X", "title", "still-ok"],
                                  env=env, stdin=subprocess.DEVNULL, capture_output=True).returncode if hits2c else 1
            check("ending the first real screen leaves the second alive and responsive",
                  (len(hits1c), len(hits2c), ok2c), (0, 1, 0))
    finally:
        for nm in (s1, s2):
            if nm:
                try:
                    with patch.object(rc, "SCREEN", real_screen):
                        for p, n, _ in rc._screen_ls(str(sd)):
                            if n == nm:
                                subprocess.run([real_screen, "-S", "%s.%s" % (p, n), "-X", "quit"],
                                               env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
                except (OSError, subprocess.SubprocessError):
                    pass
        subprocess.run([real_screen, "-wipe"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        shutil.rmtree(root, ignore_errors=True)


def test_dispatch_end_to_end(rc):
    print("dispatch end-to-end: long repo cut, plumb log contract, custom labels, impossible SCREENDIR")
    base = Path(mk_short_dir("wr-e2e-"))
    try:
        (base / "gitconfig").write_text("[user]\n\tname = Test\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        cfg = base / "cfg"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "wharf-runs").mkdir(parents=True)
        (cfg / "lighthouse").mkdir(parents=True)
        (cfg / "home").write_text(str(ROOT) + "\n")
        (cfg / "regatta/laptop").write_text("laptop\n")
        (cfg / "regatta/owner").write_text("Sam\n")
        (cfg / "wharf-runs/dispatch-host").write_text("buildbox\n")
        (cfg / "wharf-runs/label-prefix").write_text("org.example.claude\n")
        (cfg / "wharf-runs/hosts-sample").write_text("off\n")
        (cfg / "lighthouse/ff-sweep").write_text("off\n")
        # repo with a long hyphenated name so Linux socket cuts inside the repo name itself
        long_repo_name = "alpha-bravo-charlie-delta-echo-foxtrot-golf-hotel-india"
        origin = base / "origin.git"
        repo = base / long_repo_name
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        git_env = dict(os.environ, GIT_CONFIG_GLOBAL=str(base / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (repo / "AGENTS.md").write_text("# Test repo\n")
        subprocess.run(["git", "-C", str(repo), "add", "AGENTS.md"], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "main"], env=git_env, check=True)
        topic = "short-t"
        branch = "claude/laptop/2026-12-25-" + topic
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", branch], env=git_env, check=True)
        (repo / "docs/handoff").mkdir(parents=True)
        (repo / ("docs/handoff/2026-12-25-" + topic + ".md")).write_text("# Brief\nTask: build it\n")
        subprocess.run(["git", "-C", str(repo), "add", "docs"], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "Seed: " + topic], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", branch], env=git_env, check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], env=git_env, check=True)

        # stand-in claude & screen
        claude_calls = base / "claude.calls"
        screen_calls = base / "screen.calls"
        claude_stub = base / "claude"
        claude_stub.write_text(
            "#!/usr/bin/env bash\n"
            "trap 'exit 0' TERM INT\n"
            "echo \"claude $*\" >> '%s'\n"
            "case \" $* \" in *\" -p \"*) echo ok; exit 0;; esac\n"
            "sid=''\nprev=''\nfor a in \"$@\"; do [ \"$prev\" = --session-id ] && sid=\"$a\"; prev=\"$a\"; done\n"
            "if [ -n \"$sid\" ]; then\n"
            "  hd=\"$HOME\"\n"
            "  mkdir -p \"$hd/.claude/sessions\" \"$hd/.claude/projects/x\"\n"
            "  now=$(( $(date +%%s) * 1000 )); old=$(( now - 700000 ))\n"
            "  printf '{\"sessionId\":\"%%s\",\"status\":\"busy\",\"statusUpdatedAt\":%%s}' \"$sid\" \"$now\" > \"$hd/.claude/sessions/$$.json\"\n"
            "  echo '{\"type\":\"assistant\",\"message\":{\"content\":[{\"type\":\"text\",\"text\":\"done\"}]}}' > \"$hd/.claude/projects/x/$sid.jsonl\"\n"
            "  sleep 0.3\n"
            "  printf '{\"sessionId\":\"%%s\",\"status\":\"idle\",\"statusUpdatedAt\":%%s}' \"$sid\" \"$old\" > \"$hd/.claude/sessions/$$.json\"\n"
            "  n=0; while [ $n -lt 100 ]; do sleep 0.1; n=$((n+1)); done\n"
            "fi\n"
            "echo ok\n" % claude_calls)
        claude_stub.chmod(0o755)
        screen_map = base / "screen.map"
        screen_stub = base / "screen"
        screen_stub.write_text(
            "#!/usr/bin/env bash\n"
            "echo \"screen $*\" >> '%s'\n"
            "case \"$1\" in\n"
            "  -U) name=$3; shift 3; \"$@\" >/dev/null 2>&1 & printf '%%s\\t%%s\\n' \"$name\" \"$!\" >> '%s'; exit 0;;\n"
            "  -ls) exit 1;;\n"
            "  -wipe) exit 0;;\n"
            "  -S) tgt=\"${2#*.}\"; p=$(awk -F '\\t' -v k=\"$tgt\" '$1==k{p=$2}END{print p}' '%s'); [ -n \"$p\" ] && kill -TERM \"$p\" 2>/dev/null; exit 0;;\n"
            "esac\n" % (screen_calls, screen_map, screen_map))
        screen_stub.chmod(0o755)

        u = base / "u"
        u.mkdir()
        seed_trust(u, repo)
        sd = u / "Library/Caches/run-seed/screen"
        launchctl_stub = base / "launchctl"
        launchctl_stub.write_text("#!/bin/sh\nexit 0\n")
        launchctl_stub.chmod(0o755)
        env = make_env(base, u, cfg, DISPATCH_CLAUDE=claude_stub, DISPATCH_SCREEN=screen_stub,
                       DISPATCH_LAUNCHCTL=launchctl_stub, DISPATCH_OPEN="true", DISPATCH_YABAI="true")

        # 1) Dry/live agreement + save/reload + full log line when socket cuts inside long repo
        full_scr = "run-%s-%s" % (long_repo_name, topic)
        want_sock = rc.screen_name(full_scr, str(sd))
        r_dry = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--dry-run"],
                               env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        check("ordinary dry-run prints fitted target", (r_dry.returncode, "in screen " + want_sock in r_dry.stdout), (0, True))
        log1 = base / "ord.log"
        r_ord = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo)],
                               env=dict(env, DISPATCH_LOG=str(log1), DISPATCH_LABEL="org.example.claude.e2e.ord"),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
        runs_d = u / "Library/Logs/claude-weekly/run-seed-runs"
        st_files = sorted(runs_d.glob("*.json"))
        st1 = rc.load(str(st_files[-1])) if st_files else {}
        log1_t = log1.read_text(encoding="utf-8", errors="replace") if log1.exists() else (r_ord.stdout + r_ord.stderr)
        check("live run saves full screen and fitted screen_socket through reload, full runner/log kept",
              (r_ord.returncode, st1.get("screen"), st1.get("screen_socket"),
               st1.get("runner"), "screen " + full_scr + "," in log1_t,
               "screen -U -dmS " + want_sock + " /bin/bash " + str(u / "Library/Caches/run-seed" / (full_scr + ".sh")) in screen_calls.read_text(),
               "-S %s.%s -X quit" % (st1.get("screen_pid"), want_sock) in screen_calls.read_text()),
              (0, full_scr, want_sock, str(u / "Library/Caches/run-seed" / (full_scr + ".sh")), True, True, True))
        if sys.platform.startswith("linux"):
            check("on Linux socket cut inside long repo name", want_sock != full_scr and len(os.fsencode(str(sd) + "/" + "9" * 7 + "." + want_sock)) <= 107, True)

        # 2) --start dry/live, custom names (finish-, merge-, bench- vs benchmark-, sextant- vs sextants-, -1a2b3c4d, keel-render, embark-apply, smoke, resume --fork) and --probe
        s_dry = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "finish-" + "f" * 40, "--dry-run"],
                               env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        want_fin = rc.screen_name("run-%s-finish-%s" % (long_repo_name, "f" * 40), str(sd))
        check("--start --dry-run shows fitted target and full runner path",
              (s_dry.returncode,
               "# screen -U -dmS %s /bin/bash %s" % (want_fin, u / "Library/Caches/run-seed" / ("run-%s-finish-%s.sh" % (long_repo_name, "f" * 40))) in s_dry.stdout),
              (0, True))
        # Custom names & label preservation via --start --dry-run (exercises real session_label fit)
        custom_names = ["bench-run", "benchmark-run", "sextant-run", "sextants-run",
                        "shared-word-alpha", "shared-word-bravo", "literal-1a2b3c4d",
                        "keel-render", "embark-apply", "smoke"]
        custom_ok = True
        for cname in custom_names:
            cr = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), cname, "--dry-run"],
                                env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            if cr.returncode != 0 or ("/run-%s-%s.sh" % (long_repo_name, cname)) not in cr.stdout:
                custom_ok = False
        rf = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "fork-custom", "--resume", "11111111-1111-1111-1111-111111111111", "--fork", "--dry-run"],
                            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        check("custom names and --resume --fork keep full custom slug without reconstruction",
              (custom_ok, rf.returncode == 0 and "--fork-session" in rf.stdout and ("/run-%s-fork-custom.sh" % long_repo_name) in rf.stdout),
              (True, True))

        # Live --start (finish-..., merge-...) inside the claude/* worktree and live --probe + plumb log contract verification
        wt_br = repo / ".claude" / "worktrees" / topic
        log_fin = base / "fin.log"
        log_mrg = base / "mrg.log"
        log_prb = base / "prb.log"
        fin_name = "finish-" + "q" * 24
        mrg_name = "merge-" + topic
        subprocess.run([str(BIN / "dispatch"), "--start", "go", str(wt_br), fin_name],
                       env=dict(env, DISPATCH_LOG=str(log_fin)), stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        subprocess.run([str(BIN / "dispatch"), "--start", "go", str(wt_br), mrg_name],
                       env=dict(env, DISPATCH_LOG=str(log_mrg)), stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        prb_dry = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--probe", "--dry-run"],
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        want_prb = rc.screen_name("run-%s-%s-probe" % (long_repo_name, topic), str(sd))
        check("--probe --dry-run shows fitted probe target", (prb_dry.returncode, want_prb in prb_dry.stdout), (0, True))
        subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--probe"],
                       env=dict(env, DISPATCH_LOG=str(log_prb), DISPATCH_LABEL="org.example.claude.e2e.prb"),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        check("start and probe logs keep full run-<long-repo>-<name> even when socket cuts inside repo",
              ("screen run-%s-%s," % (long_repo_name, fin_name) in log_fin.read_text(),
               "screen run-%s-%s," % (long_repo_name, mrg_name) in log_mrg.read_text(),
               "screen run-%s-%s-probe," % (long_repo_name, topic) in log_prb.read_text()),
              (True, True, True))

        # Verify plumb's real dispatch_logs and export_dlog on the logs dispatch actually wrote (no == started: line!)
        trimlib_p = ROOT / "modules/plumb/lib/trimlib.py"
        ur_p = ROOT / "modules/plumb/bin/usage-report"
        if trimlib_p.exists() and ur_p.exists():
            trimlib = load_mod("plumb_trimlib", trimlib_p)
            ur = load_mod("plumb_ur", ur_p)
            dlog_dir = base / "plumb-dlogs"
            dlog_dir.mkdir()
            for idx, (src_log, tag) in enumerate([(log1, "ord"), (log_fin, "fin"), (log_mrg, "mrg"), (log_prb, "prb")]):
                # strip any == started: line so plumb must recover topic from the screen line alone
                cleaned = "\n".join(l for l in src_log.read_text().splitlines() if not l.startswith("== started:")) + "\n"
                (dlog_dir / ("2026-12-25-%s.log" % tag)).write_text(cleaned)
            dl = trimlib.dispatch_logs([str(dlog_dir / "*.log")])
            topics_found = {v.get("topic") for v in dl.values()}
            check("plumb dispatch_logs recovers full ordinary, finish, merge and probe topics without == started:",
                  {topic, fin_name, mrg_name, topic + "-probe"} <= topics_found, True)
            # export_dlog: open lines kept, hot session withheld, no shortened socket token
            judge = (lambda r: True, lambda t: True)
            kept_ord = "\n".join(ur.export_dlog(dlog_dir / "2026-12-25-ord.log", judge, hot=set()) or [])
            kept_fin = "\n".join(ur.export_dlog(dlog_dir / "2026-12-25-fin.log", judge, hot=set()) or [])
            kept_prb = "\n".join(ur.export_dlog(dlog_dir / "2026-12-25-prb.log", judge, hot=set()) or [])
            withheld_hot = ur.export_dlog(dlog_dir / "2026-12-25-ord.log", judge, hot={st1["session"]})
            short_tokens = [s for s in (want_sock, want_fin, want_prb) if s != full_scr]
            all_kept = kept_ord + "\n" + kept_fin + "\n" + kept_prb
            leaked = any(tok in all_kept for tok in short_tokens if tok not in full_scr)
            check("plumb export_dlog keeps full open lines, withholds hot session, leaks no shortened socket",
                  ("screen run-%s-%s," % (long_repo_name, topic) in kept_ord,
                   "screen run-%s-%s," % (long_repo_name, fin_name) in kept_fin,
                   "screen run-%s-%s-probe," % (long_repo_name, topic) in kept_prb,
                   withheld_hot == [], not leaked),
                  (True, True, True, True, True))

        # 3) Impossible SCREENDIR cases (enforced on Linux; macOS leaves names unchanged)
        if sys.platform.startswith("linux"):
            deep = base / ("d" * 55) / "u"   # deep/Library/Caches/run-seed/screen > 90 bytes -> avail < 16
            deep.mkdir(parents=True)
            seed_trust(deep, repo)
            ienv = make_env(base, deep, cfg, DISPATCH_CLAUDE=claude_stub, DISPATCH_SCREEN=screen_stub,
                            DISPATCH_LAUNCHCTL=launchctl_stub, DISPATCH_OPEN="true", DISPATCH_YABAI="true")
            screen_calls.write_text("")
            claude_calls.write_text("")
            # dry runs: ordinary, --start, --probe -> nonzero, same plain reason, no side effects
            dr_ord = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--dry-run"],
                                    env=ienv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            dr_st = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "t1", "--dry-run"],
                                   env=ienv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            dr_prb = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--probe", "--dry-run"],
                                    env=ienv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            check("impossible SCREENDIR dry runs refuse nonzero with plain reason",
                  (dr_ord.returncode != 0 and "DRY RUN: refused" in dr_ord.stdout and "need at least 16" in dr_ord.stdout,
                   dr_st.returncode != 0 and "need at least 16" in dr_st.stderr,
                   dr_prb.returncode != 0 and "DRY RUN: refused" in dr_prb.stdout and "need at least 16" in dr_prb.stdout),
                  (True, True, True))
            # ordinary live fire: nonzero, lock released, no screen/claude
            ilog = base / "imp-ord.log"
            r_imp = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo)],
                                   env=dict(ienv, DISPATCH_LOG=str(ilog), DISPATCH_LABEL="org.example.claude.imp.ord"),
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True)
            ilog_t = ilog.read_text() if ilog.exists() else (r_imp.stdout + r_imp.stderr)
            check("impossible SCREENDIR ordinary fire refuses nonzero, frees lock, calls no screen/claude",
                  (r_imp.returncode != 0, "FAILED:" in ilog_t and "need at least 16" in ilog_t,
                   not (deep / "Library/Caches/run-seed/start.lock").exists(),
                   screen_calls.read_text() == "", claude_calls.read_text() == ""),
                  (True, True, True, True, True))
            # --start with force mark: refused BEFORE spend_mark -> force mark intact!
            mark_dir = deep / "Library/Caches/run-seed/force"
            mark_dir.mkdir(parents=True)
            mark_file = mark_dir / "sess-force"
            mark_file.write_text(str(repo) + "\n")
            ilog_st = base / "imp-start.log"
            r_imp_st = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "t-force", "--priority", "force"],
                                      env=dict(ienv, DISPATCH_LOG=str(ilog_st), CLAUDE_CODE_SESSION_ID="sess-force"),
                                      stdin=subprocess.DEVNULL, capture_output=True, text=True)
            ilog_st_t = ilog_st.read_text() if ilog_st.exists() else ""
            check("impossible SCREENDIR --start refuses before spending force mark, frees lock",
                  (r_imp_st.returncode, ilog_st.exists(), "FAILED:" in ilog_st_t and "need at least 16" in ilog_st_t,
                   mark_file.exists(), not (mark_dir / "sess-force.spent").exists(),
                   not (deep / "Library/Caches/run-seed/start.lock").exists(),
                   screen_calls.read_text() == ""),
                  (1, True, True, True, True, True, True))
            # --probe: refused BEFORE clock canary start!
            clock_calls = base / "clock.calls"
            clock_stub = base / "clock"
            clock_stub.write_text("#!/bin/sh\necho \"$*\" >> '%s'\nexit 0\n" % clock_calls)
            clock_stub.chmod(0o755)
            acct_stub = base / "acct"
            acct_stub.write_text("#!/bin/sh\nprintf '{\"account\":\"acct-a\",\"env\":{},\"reason\":\"ok\"}\\n'\n")
            acct_stub.chmod(0o755)
            ilog_prb = base / "imp-probe.log"
            r_imp_prb = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--probe", "--account", "auto"],
                                       env=dict(ienv, DISPATCH_LOG=str(ilog_prb), DISPATCH_LABEL="org.example.claude.imp.prb",
                                                DISPATCH_CLOCK=str(clock_stub), DISPATCH_ACCOUNT=str(acct_stub)),
                                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
            check("impossible SCREENDIR --probe refuses before writing canary start, frees lock",
                  (r_imp_prb.returncode != 0, not clock_calls.exists(),
                   not (deep / "Library/Caches/run-seed/start.lock").exists(),
                   screen_calls.read_text() == ""),
                  (True, True, True, True))
            # Claimed build (fromq) and queued finish (landq): each returns claim EXACTLY ONCE (no second word from cleanup!)
            qcalls = base / "q.calls"
            qstub = base / "qstub.py"
            qstub.write_text(
                "import json, sys\n"
                "open(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                "v = sys.argv[1]\n"
                "if v == 'mine':\n"
                "    print(json.dumps({'id': sys.argv[2], 'branch': %r, 'repo': %r, 'state': 'claimed'}))\n"
                "    sys.exit(0)\n"
                "if v == 'refused':\n"
                "    print('queue ' + sys.argv[2] + ': queued')\n"
                "    sys.exit(0)\n"
                "if v == 'unfinished':\n"
                "    print('0')\n"
                "    sys.exit(0)\n"
                "sys.exit(0)\n" % (str(qcalls), branch, str(repo)))
            # Claimed build
            qcalls.write_text("")
            ilog_qb = base / "imp-qb.log"
            r_qb = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--from-queue", "fleet:r--t"],
                                  env=dict(ienv, DISPATCH_LOG=str(ilog_qb), DISPATCH_QUEUE_BIN=str(qstub),
                                           DISPATCH_LABEL="org.example.claude.q1"),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True)
            qblines = [l for l in qcalls.read_text().splitlines() if l.startswith(("refused ", "failed ", "ended "))]
            check("impossible SCREENDIR claimed build returns claim via host_fail once (no cleanup duplicate)",
                  (r_qb.returncode != 0, len(qblines), "--host-failure" in qblines[0], "--cls host" in qblines[0],
                   "--code screen" in qblines[0], not (deep / "Library/Caches/run-seed/start.lock").exists()),
                  (True, 1, True, True, True, True))
            # Queued finish (--start --queued QID --job L)
            qcalls.write_text("")
            ilog_qf = base / "imp-qf.log"
            r_qf = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "fin-q", "--queued", "fleet:r--fin", "--job", "lbl-fin"],
                                  env=dict(ienv, DISPATCH_LOG=str(ilog_qf), DISPATCH_QUEUE_BIN=str(qstub)),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True)
            qflines = [l for l in qcalls.read_text().splitlines() if l.startswith(("refused ", "failed ", "ended "))]
            qf0 = qflines[0] if qflines else ""
            check("impossible SCREENDIR queued finish returns claim via lock_back once (no cleanup duplicate)",
                  (r_qf.returncode != 0, len(qflines), "--start-held" in qf0, "--cls host" in qf0,
                   "--code screen" in qf0, not (deep / "Library/Caches/run-seed/start.lock").exists()),
                  (True, 1, True, True, True, True))
            # Non-screen launches (--headless) still work under impossible SCREENDIR AND take base_merge!
            # Create the impossible screen dir so base_merge actually exercises its fit-refusal (exit 2) fallback.
            (deep / "Library/Caches/run-seed/screen").mkdir(parents=True, mode=0o700, exist_ok=True)
            (repo / "main-ahead.txt").write_text("ahead\n")
            subprocess.run(["git", "-C", str(repo), "add", "main-ahead.txt"], env=git_env, check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "main ahead"], env=git_env, check=True)
            subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "main"], env=git_env, check=True)
            hlog = base / "imp-hl.log"
            r_hl = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--headless"],
                                  env=dict(ienv, DISPATCH_LOG=str(hlog), DISPATCH_LABEL="org.example.claude.imp.hl"),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True)
            r_hl_st = subprocess.run([str(BIN / "dispatch"), "--start", "go", str(repo), "hl-st", "--headless", "--dry-run"],
                                     env=ienv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            r_hl_prb = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), "--probe", "--headless", "--dry-run"],
                                      env=ienv, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            check("headless launches still work and take base_merge under impossible SCREENDIR",
                  (r_hl.returncode, "merged origin/main into " + branch in hlog.read_text(),
                   r_hl_st.returncode, r_hl_prb.returncode),
                  (0, True, 0, 0))
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    rc = load_mod("dispatch_rc_s1", BIN / "dispatch-rc")
    td = Path(mk_short_dir("wr-s1-"))
    try:
        test_screen_name_unit(rc)
        test_record_readers(rc, td)
        test_screen_check_guards(rc, td)
        test_real_two_screens(rc)
        test_dispatch_end_to_end(rc)
    finally:
        shutil.rmtree(td, ignore_errors=True)
    if fails:
        print("screen_socket_cases: %d failed" % fails)
        sys.exit(1)
    print("screen_socket_cases: all passed")


if __name__ == "__main__":
    main()
