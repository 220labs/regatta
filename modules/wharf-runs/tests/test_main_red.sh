#!/usr/bin/env bash
# red-main-card: a landing's red that main shares here waits on one helm card; health's host-config veto and heal.
set -eu
M="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
here=""   # the run beside the last block, until it was waited for
trap '[ -z "$here" ] || { kill "$here" 2>/dev/null || true; cat "$T/profile-here.out" 2>/dev/null || true; }; rm -rf "$T"' EXIT
mkdir -p "$T/seat" "$T/config/regatta"
printf '%s\n' "$T/logs" > "$T/config/regatta/log-dir"
# PyYAML is installed per user on macOS (ci_build.py parses check.yml with it): preserve its site when HOME moves.
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
echo "bounded answers and whole listings from GitHub Actions (park-wakes-redo S41, S42): tests/test_ci_actions.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_ci_actions.py"
echo "which run of main counts (park-wakes-redo S51): tests/test_ci_main.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_ci_main.py"
echo "a build's frozen red and committed wait (park-wakes-redo S19): tests/test_build_red.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_build_red.py"
echo "validate the build's frozen CI summary and resolve red context (park-wakes-redo S48, S49): tests/test_ci_build.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_ci_build.py"
echo "validate the complete PR attempt (park-wakes-redo S50): tests/test_ci_pr_attempt.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_ci_pr_attempt.py"
echo "compare every failed CI suite (park-wakes-redo S52): tests/test_ci_compare.py"
TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" python3 -B "$M/tests/test_ci_compare.py"
env -i PATH="$PATH" TMPDIR="$T" HOME="$T/seat" REGATTA_CONFIG="$T/config" PYTHONDONTWRITEBYTECODE=1 \
  python3 -B - "$M" "$T" <<'PY'
import contextlib
import importlib.util
from importlib.machinery import SourceFileLoader
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

module, temp = map(Path, sys.argv[1:])
sys.path.insert(0, str(module.parent / "regatta/tests"))
import own_config
own_config.own(temp, "test_main_red.sh")


def load(name, path):
    loader = SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


mr = load("main_red", module / "bin/main_red.py")
af = load("af_main_red", module / "bin/autofinish-run")
dq = load("dq_main_red", module / "bin/dispatch-queue")
hf = load("health_faults", module.parent / "lighthouse/lib/health_faults.py")
mr.common.host_name = lambda: "laptop"
hf.common.host_name = lambda: "laptop"
real_ready = mr.lander_ready
mr.lander_ready = lambda repo: None   # None: the lander here would re-put it
real_landing_session, mr.landing_session = mr.landing_session, lambda wt: None
dq._HOST = "laptop"
repo = temp / "repo"
repo.mkdir()
CHECK = str(module / "bin/check")


def git(*args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, stderr=subprocess.PIPE).strip()


def commit(path, text, msg):
    (repo / path).write_text(text)
    git("add", ".")
    git("commit", "-qm", msg)


git("init", "-q", "-b", "main")
git("config", "user.name", "Test")
ADDR = "test" + chr(64) + "example.invalid"   # a fixture address built, never written whole (the publish gate)
git("config", "user.email", ADDR)
(repo / "AGENTS.md").write_text('- check: `bash suite.sh`\n- check-needs: macos,host-config\n')
commit("suite.sh", 'echo "ok first case"; echo "FAIL shared hook drift"; exit 1\n', "fixture: red main")
git("update-ref", "refs/remotes/origin/main", "HEAD")
git("checkout", "-qb", "claude/laptop/2026-11-30-one")
commit("change.md", "branch change\n", "fixture: build")
runs = 0


def branch_run(*extra):
    """A real check run of the branch, its own --out folder: the meta and rows check_compare reads."""
    global runs
    runs += 1
    out = temp / ("out%d" % runs)
    p = subprocess.run(["bash", CHECK, str(repo), "--local", "--out", str(out), *extra],
                       capture_output=True, text=True, timeout=600)
    assert (out / "summary").exists(), (p.returncode, p.stdout[-2000:], p.stderr[-2000:])
    return out


def compare(out):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mr.compare(repo, out)
    return rc, buf.getvalue()


# Only the autofinish-run landing's own session waits on a card: a typed /finish records no stop the lander re-puts.
state = Path(git("rev-parse", "--absolute-git-dir")) / "claude" / mr.common.AUTOFINISH_RUN
state.parent.mkdir(exist_ok=True)
with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "aaaaaaaa-1111"}):
    assert "no autofinish-run landing" in real_landing_session(repo)
    state.write_text(json.dumps({"session": "bbbbbbbb-2222"}))
    assert "not the landing's run" in real_landing_session(repo)
    state.write_text(json.dumps({"session": "aaaaaaaa-1111", "ended": "2026-12-11T00:00:00Z"}))
    assert "no autofinish-run landing" in real_landing_session(repo)
    state.write_text(json.dumps({"session": "aaaaaaaa-1111"}))
    assert real_landing_session(repo) is None
with patch.dict(os.environ, {}, clear=False):
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    assert "not the landing's run" in real_landing_session(repo)
state.unlink()
print("ok: compare waits only for the autofinish-run landing's own session, never a typed /finish")

out = branch_run()
assert "rc=1" in (out / "summary").read_text(), (out / "summary").read_text()
assert compare(out)[0] == 1 and mr.read()["cards"] == {}   # no refresh has run here: no card it could clear
assert mr.refresh() == 0 and mr.refresh_age() < 60
rc, text = compare(out)
assert rc == 75 and text.startswith("⏳ ") and "main is red on laptop" in text, (rc, text)
assert mr.common.closing_kind(text.strip()) == "lander"
data = mr.read()
key = next(iter(data["cards"]))
brief = Path(data["cards"][key]["brief"])
assert "shared hook drift" in brief.read_text()
original = brief.stat().st_mtime_ns
tip = git("rev-parse", "HEAD")
assert mr.waiting(str(repo), git("branch", "--show-current"), {tip}) == (False, [key])
assert mr.read()["cards"][key]["mode"] == "attended" and mr.read()["cards"][key]["login"]["home"].endswith("/seat")
why = af.road_main_red(SimpleNamespace(primary=repo, branch=git("branch", "--show-current")), {"gate": "main-red", "tip": tip})
assert why and mr.MAIN_RED_WAIT in why and why.rc == 3, why
why = af.road_main_red(SimpleNamespace(primary=repo, branch="claude/laptop/none"), {"gate": "main-red", "tip": tip})
assert why and why.rc == af.DEAD_ROAD_RC and mr.MAIN_RED_WAIT not in why, why   # no wait: the owner's, never unbounded
with mr.locked() as data:
    data["cards"][key]["opened"] -= mr.CARD_MAX_AGE + 60
why = af.road_main_red(SimpleNamespace(primary=repo, branch=git("branch", "--show-current")), {"gate": "main-red", "tip": tip})
assert why and mr.MAIN_RED_WAIT not in why and "past" in why, why   # an old card's wait is bound and raised
with mr.locked() as data:
    data["cards"][key]["opened"] += mr.CARD_MAX_AGE + 60
git("checkout", "-qb", "claude/laptop/2026-11-30-two")
assert compare(branch_run())[0] == 75
assert len(mr.read()["cards"]) == 1 and brief.stat().st_mtime_ns == original
assert len(mr.read()["waits"]) == 2
assert len(git("worktree", "list", "--porcelain").split("worktree ")) == 2   # main's checkout is gone again
t = SimpleNamespace(primary=repo, path=repo, branch=git("branch", "--show-current"), tip=tip)
with patch.object(af, "run_record", return_value=("fixture", {})), patch.object(af, "last_reply", return_value=text):
    assert af.read_outcome(t, "fixture", 0)[2] == "main-red"
quoted = ("Earlier the check said:\n\n> " + text.strip() + "\n\nShipped: #9\n\n"
          + mr.common.marked("idle", mr.common.IDLE_PREFIX + "launched"))
assert mr.common.ending(quoted)[0] == "idle", mr.common.ending(quoted)   # the case tests what it says it tests
with patch.object(af, "run_record", return_value=("fixture", {})), patch.object(af, "last_reply", return_value=quoted):
    assert af.read_outcome(t, "fixture", 0)[2] != "main-red"   # only the reply's own closing line is a main-red stop
with patch.object(af, "run_record", return_value=("fixture", {})), patch.object(
        af, "last_reply", return_value=mr.common.marked("lander", mr.common.LANDER_PREFIX + "main is red on laptop — helm card made-up")):
    assert af.read_outcome(t, "fixture", 0)[2] != "main-red"
assert "main-red" in dq.FINISH_ROADS
with patch.object(af, "slug", return_value="example/repo"), patch.object(af.common, "find_pr", return_value={"number": 1}), \
     patch.object(af, "post_comment", side_effect=lambda slug, pr, body: (1, body)):
    _, body = af.comment(t, {"session": "fixture"}, "stopped", "main-red", [text.strip()])
    assert "The lander retries" in body and "Nothing retries" not in body
print("ok: two landings share one card and one fix brief, and main's checkout is removed after each compare")

# A case only the branch fails, a run that no longer speaks for HEAD, or a run of part of the line: no wait.
git("checkout", "-qb", "claude/laptop/2026-11-30-three")
commit("suite.sh", 'echo "ok first case"; echo "FAIL shared hook drift"; echo "FAIL branch regression"; exit 1\n',
       "fixture: a new failure")
assert compare(branch_run())[0] == 1
commit("suite.sh", 'echo "FAIL shared hook drift"; exit 1\n', "fixture: a case main ran is missing")
assert compare(branch_run())[0] == 1
commit("suite.sh", 'echo "ok first case"; echo "FAIL shared hook drift"; exit 2\n', "fixture: another exit")
assert compare(branch_run())[0] == 1
commit("suite.sh", 'echo "ok first case"; echo "FAIL shared hook drift"; exit 1\n', "fixture: main's red again")
stale = branch_run()
commit("other.md", "later\n", "fixture: a later commit")
assert compare(stale)[0] == 1
assert compare(branch_run("--only", "bash suite.sh"))[0] == 1
assert len(mr.read()["cards"]) == 1 and len(mr.read()["waits"]) == 2
print("ok: a new or missing case, another exit, a stale run and a partial run keep the ordinary stop")

# A branch whose check ran before /finish's rebase: main gained a case since its fork, and the red is still main's.
git("checkout", "-q", "main")
commit("suite.sh", 'echo "ok first case"; echo "ok a newer case on main"; echo "FAIL shared hook drift"; exit 1\n',
       "fixture: main gains a case")
git("update-ref", "refs/remotes/origin/main", "HEAD")
git("checkout", "-q", "claude/laptop/2026-11-30-two")
assert compare(branch_run())[0] == 75 and len(mr.read()["cards"]) == 1
git("checkout", "-q", "main")
git("reset", "-q", "--hard", "HEAD~1")
git("update-ref", "refs/remotes/origin/main", "HEAD")
print("ok: a case main added since the fork is no reason to stop a branch not yet rebased")

# Main fixed: refresh reruns the command on main here and clears the card; nothing fetches or moves the branch.
git("checkout", "-q", "main")
commit("suite.sh", 'echo "ok first case"\n', "fixture: repair main")
git("update-ref", "refs/remotes/origin/main", "HEAD")
git("checkout", "-q", "claude/laptop/2026-11-30-two")
before = git("rev-parse", "HEAD")
mr.refresh()
assert mr.waiting(str(repo), git("branch", "--show-current"), {tip}) == (True, [key])
assert af.road_main_red(SimpleNamespace(primary=repo, branch=git("branch", "--show-current")),
                        {"gate": "main-red", "tip": tip}) is None
assert git("rev-parse", "HEAD") == before
assert len(git("worktree", "list", "--porcelain").split("worktree ")) == 2
assert mr.read()["cards"][key]["cleared_base"] == git("rev-parse", "main")
old_main = git("rev-parse", "main~1")
git("update-ref", "refs/remotes/origin/main", old_main)   # a landing that still sees the red main
assert compare(branch_run())[0] == 1 and mr.read()["cards"][key]["cleared"] is True   # never reopened
with mr.locked() as data:
    data["cards"][key].update(cleared_base=old_main, cleared_ctx="health")
err = io.StringIO()
with contextlib.redirect_stderr(err):
    assert compare(branch_run())[0] == 1
assert "health cannot see" in err.getvalue() and mr.read()["cards"][key]["cleared"] is True, err.getvalue()
git("update-ref", "refs/remotes/origin/main", "main")
with mr.locked() as data:
    data["cards"][key].update(cleared_base=git("rev-parse", "main"), cleared_ctx="session")
print("ok: green main clears the card, a landing on an older main never reopens it, a red health cannot see is the "
      "ordinary stop, and the road is released")

# A refresh that read a card before a landing joined it clears nothing; the next one does.
import time as _time
with mr.locked() as data:
    data["cards"][key].update(cleared=False, touched=_time.time() + 3600)
with contextlib.redirect_stdout(io.StringIO()):
    mr.refresh()
assert mr.read()["cards"][key]["cleared"] is False
with mr.locked() as data:
    data["cards"][key]["touched"] = 0
with contextlib.redirect_stdout(io.StringIO()):
    mr.refresh()
assert mr.read()["cards"][key]["cleared"] is True
print("ok: a clear never overwrites a wait that joined the card during the refresh's run")

# A card whose command main's line dropped is cleared with that reason; a card of a gone repo too.
with mr.locked() as data:
    data["cards"]["gone1"] = dict(data["cards"][key], suite="bash dropped.sh", cleared=False, brief="b")
    data["cards"]["gone2"] = dict(data["cards"][key], repo=str(temp / "no-such-repo"), cleared=False, brief="b")
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    assert mr.refresh() == 0
cards = mr.read()["cards"]
assert cards["gone1"]["cleared"] and "no longer names" in cards["gone1"]["cleared_why"], cards["gone1"]
assert cards["gone2"]["cleared"] and "gone" in cards["gone2"]["cleared_why"], cards["gone2"]
# …and one CI runs since (checks-ci-only, 2026-12-22): its red is CI's, so no host holds a card for it
with mr.locked() as data:
    data["cards"]["onci"] = dict(data["cards"][key], suite="bash modules/a/tests/check.sh", cleared=False, brief="b")
with contextlib.redirect_stdout(io.StringIO()), patch.object(
        mr, "main_run", side_effect=mr.GoneFromLine("check: refused — x is " + mr.ON_CI)):
    assert mr.refresh() == 0
onci = mr.read()["cards"]["onci"]
assert onci["cleared"] and onci["cleared_why"].startswith("CI runs it now"), onci
with mr.locked() as data:
    del data["cards"]["gone1"], data["cards"]["gone2"], data["cards"]["onci"]
# refresh runs under the card's own login and mode, keeping health's BOOTSTRAP_UNATTENDED (launchd reads no Drive)
with patch.dict(os.environ, {"BOOTSTRAP_UNATTENDED": "1"}):
    env = mr.card_env({"login": {"home": "/h", "config": "/c", "claude": ""}, "mode": "unattended"})
assert env["HOME"] == "/h" and env["REGATTA_CONFIG"] == "/c" and "CLAUDE_CONFIG_DIR" not in env
assert env.get("CLAUDE_UNATTENDED") and env.get("BOOTSTRAP_UNATTENDED") == "1"
print("ok: a dropped command or a gone repo clears its card; refresh runs in the card's login and mode")

# Health withholds host-config only: a repo that declares it skips this host, any other repo does not; grants and
# live limits are never written, and a recovery restores nothing the owner removed.
cfg = Path(os.environ["REGATTA_CONFIG"])
(cfg / "wharf-runs").mkdir()
(cfg / "wharf-runs/features").write_text("laptop:finish-queue,host-config\n")
(cfg / "live/wharf-runs").mkdir(parents=True)
limit = cfg / "live/wharf-runs/run-cap"
limit.write_text("laptop:3\n")
plain = temp / "plain"
subprocess.check_call(["git", "init", "-q", "-b", "main", str(plain)])
subprocess.check_call(["git", "-C", str(plain), "-c", "user.name=T", "-c", "user.email=" + ADDR,
                       "commit", "-q", "--allow-empty", "-m", "fixture: no declaration"])
dq.berth_candidates = lambda repo, host: (["laptop", "buildbox"], {})
assert dq.repo_check_needs(str(repo)) == (["macos", "host-config"], None)
# a git read that fails holds the repo's work and is asked again, never cached as "no declaration"
dq._CHECK_NEEDS.clear()
real_git_in = dq.git_in
asked = []
def hung(wt, *a, **k):
    asked.append(a)
    return 124, ""
with patch.object(dq, "git_in", hung):
    needs, why = dq.repo_check_needs(str(plain))
    assert needs == [] and why and "did not read" in why, why
    assert "did not read" in dq.host_config_refusal({"repo": str(plain), "kind": "build", "needs": []}, "laptop")
    # judged in the claim alone: eligibility (which an enqueue reads as "no host meets this run") queues it
    assert dq.eligibility({"repo": str(plain), "kind": "build", "needs": []}, "laptop", {}) is None
    # a hung checkout is asked once a pass, never once per entry and host (the landing review)
    assert len(asked) == 1, asked
dq._CHECK_NEEDS[str(plain)] = dq._CHECK_NEEDS[str(plain)][:2] + (0,)   # its hold has run out: the next ask reads
assert dq.repo_check_needs(str(plain)) == ([], None) and dq._CHECK_NEEDS[str(plain)][2] is None
assert dq.repo_check_needs(str(plain)) == ([], None) and str(plain) in dq._CHECK_NEEDS
# a .git that git refuses (dubious ownership, a torn HEAD: exit 128) holds the work, never "no contract"
torn = temp / "torn"
subprocess.check_call(["git", "init", "-q", "-b", "main", str(torn)])
(torn / ".git/HEAD").write_text("garbage\n")
needs, why = dq.repo_check_needs(str(torn))
assert needs == [] and why and "git exit 128" in why, why
# anchored to its own .git: a torn repo, or an empty .git, inside another repo never reads the outer one's contract
(repo / "inner").mkdir()
subprocess.check_call(["git", "init", "-q", "-b", "main", str(repo / "inner")])
(repo / "inner/.git/HEAD").write_text("garbage\n")
needs, why = dq.repo_check_needs(str(repo / "inner"))
assert needs == [] and why and "git exit 128" in why, why
(repo / "hollow/.git").mkdir(parents=True)
assert dq.repo_check_needs(str(repo / "hollow")) == ([], None)   # no repository of its own: no contract, never repo's
# the lander says when this branch's one main-red start is spent, so compare takes the ordinary stop (round 2)
with patch.object(af, "lander_entry", lambda t: {"relaunches": {"main-red": 1}}):
    assert "main-red road is spent" in af.road_left(str(repo), "main-red")
with patch.object(af, "lander_entry", lambda t: {}):
    assert af.road_left(str(repo), "main-red") is None
def unreadable(t):
    raise af.StoreUnreadable("not JSON")
with patch.object(af, "lander_entry", unreadable):
    assert "does not read" in af.road_left(str(repo), "main-red")
# the done road is per tip: this tip's spent start is spent (round 3)
tip_now = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
with patch.object(af, "lander_entry", lambda t: {"done_tips": {tip_now: 1}}):
    assert "done road is spent" in af.road_left(str(repo), "done")
# a torn .git that lost its HEAD still holds its work, never "no contract" (round 3)
headless = temp / "headless"
subprocess.check_call(["git", "init", "-q", "-b", "main", str(headless)])
(headless / ".git/HEAD").unlink()
needs, why = dq.repo_check_needs(str(headless))
assert needs == [] and why and "git exit 128" in why, why
# compare names the lander's own reason, never a fixed "no armed lander" (round 3)
def spent_run(argv, **kw):
    assert argv[-4:] == ["--worktree", str(repo), "--road-left", "main-red"], argv
    return subprocess.CompletedProcess(argv, 3, "not armed: the main-red road is spent for this branch (1 of 1)\n", "")
with patch.object(mr.common, "tool", lambda name: "/bin/true"), patch.object(mr.subprocess, "run", spent_run):
    got = real_ready(repo)
    assert got == "the main-red road is spent for this branch (1 of 1)", got
with patch.object(mr.common, "tool", lambda name: "/bin/true"), \
     patch.object(mr.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "armed\n", "")):
    assert real_ready(repo) is None
assert dq.repo_check_needs(str(temp / "no-such-checkout")) == ([], None)   # a gone repo: no contract, as before
(temp / "not-a-repo").mkdir()
assert dq.repo_check_needs(str(temp / "not-a-repo")) == ([], None)          # a folder git calls no repository too
build = {"repo": str(repo), "kind": "build", "needs": []}
with patch.object(dq.sys, "platform", "darwin"):
    assert dq.eligibility(build, "laptop", dq.features()) is None and dq.host_config_refusal(build, "laptop") is None
    hf.features(["hooks"])
    # live state is the claim's: eligibility (what an enqueue's "no host meets" reads) still says yes
    assert dq.eligibility(build, "laptop", dq.features()) is None
    why = dq.host_config_refusal(build, "laptop")
    assert why and "health withholds host-config on laptop" in why and "hooks" in why, why
    why = dq.host_config_refusal(dict(build, kind="finish", needs=["finish-queue"]), "laptop")
    assert why and "health withholds host-config" in why, why
    assert dq.host_config_refusal(dict(build, repo=str(plain)), "laptop") is None
    assert dq.host_config_refusal(dict(build, repo=str(plain), needs=["host-config"]), "laptop")   # an entry's own need
    hf.features([])
    assert dq.host_config_refusal(build, "laptop") is None
    veto = Path(dq.common.LOG_DIR) / dq.HEALTH_VETO
    veto.write_text("{torn")
    why = dq.host_config_refusal(build, "laptop")
    assert why and "does not read" in why, why
    assert dq.host_config_refusal(dict(build, repo=str(plain)), "laptop") is None
    veto.unlink()
    assert dq.host_config_refusal(build, "laptop") is None
with patch.object(dq.sys, "platform", "linux"):
    why = dq.eligibility(build, "laptop", dq.features())
    assert why and "not running macOS" in why, why
assert limit.read_text() == "laptop:3\n"
assert (cfg / "wharf-runs/features").read_text() == "laptop:finish-queue,host-config\n"
print("ok: health withholds host-config from the repos that need it, restores it green, and writes no grant or limit")

overlay = temp / "overlay"
overlay.mkdir()
bootstrap = overlay / "bootstrap.sh"
bootstrap.write_text('#!/bin/sh\ncase "$1" in --hooks|--config) echo "$1" >> "$(dirname "$0")/repairs";; --check) echo ok;; *) exit 64;; esac\n')
bootstrap.chmod(0o755)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    healed = hf.heal(overlay, "⚠ hooks: bootstrap.sh --hooks\n⚠ config: bootstrap.sh --config\n",
                     [str(bootstrap), "--check"])
assert healed.returncode == 0 and "healed" in buf.getvalue()
assert (overlay / "repairs").read_text().splitlines() == ["--hooks"]   # --config is sync.py's guarded road, never run here
(overlay / "repairs").unlink()
assert hf.heal(overlay, "⚠ config: bootstrap.sh --config\n", [str(bootstrap), "--check"]) is None
assert not (overlay / "repairs").exists()
assert hf.repairs("⚠ Local Network consent required\n⚠ privacy plugin refuses check") == []
assert hf.repairs("ok bootstrap.sh --hooks") == []
assert limit.read_text() == "laptop:3\n"
bootstrap.write_text('#!/bin/sh\n[ "$1" != --check ] || { echo FAIL; exit 1; }\n')
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    still_red = hf.heal(overlay, "⚠ hooks: bootstrap.sh --hooks", [str(bootstrap), "--check"])
assert still_red.returncode == 1 and "healed" not in buf.getvalue()
print("ok: advised repairs say healed only after recheck; consent and plugins stay manual")

# Only a host-state fault class withholds host-config: a red of main's own content (a budget, a frontmatter) is every
# host's, and a veto for it would refuse the build that fixes main.
def veto_after(text, rc):
    outf, rcf = temp / "hc.out", temp / "hc.rc"
    outf.write_text(text)
    rcf.write_text(str(rc))
    with patch.object(sys, "argv", ["health_faults.py", "", str(outf), str(rcf)]), \
         contextlib.redirect_stdout(io.StringIO()):
        hf.main()
    return json.loads((Path(hf.common.LOG_DIR) / dq.HEALTH_VETO).read_text())["withheld"]


assert veto_after("⚠ budget rules/ 30000 bytes — over\n", 1) == []
assert veto_after("⚠ settings drift (bootstrap.sh --config)\n", 1) == ["host-config"]
assert veto_after("all green\n", 0) == []
# a check killed or crashed with no failure line reached no verdict: the last veto stands (the landing review)
assert veto_after("⚠ hooks drift (bootstrap.sh --hooks)\n", 1) == ["host-config"]
assert veto_after("Killed\n", 137) == ["host-config"]
assert veto_after("all green\n", 0) == []
print("ok: only a host-state fault class withholds host-config; main's own content red withholds nothing, "
      "and a check that reached no verdict keeps the last veto")

sys.path.insert(0, str(module.parent / "helm/bin"))
import helm_render
with patch.object(helm_render.helmlib, "guarded", return_value=False), \
     patch.object(helm_render.helmlib, "guard_unread", return_value=False):
    assert helm_render.local_main_red_cards() == []  # recovered card is gone
    with mr.locked() as data:
        data["cards"][key]["cleared"] = False
    cards = helm_render.local_main_red_cards()
    assert len(cards) == 1 and cards[0]["title"] == "main is red on laptop: bash suite.sh", cards
    first = helm_render.card_hash(cards[0])
    with mr.locked() as data:
        data["cards"][key]["opened"] = data["cards"][key]["opened"] + 86400   # the same key reopened a day later
    assert helm_render.card_hash(helm_render.local_main_red_cards()[0]) != first   # a Done on the old one never holds it
    # the board's own road: stalls.judge's rows for this host (main_red_view) replace the store's, and keep the opening
    import stalls
    viewed = helm_render.local_main_red_cards(stalls.main_red_view(()))
    assert viewed and helm_render.card_hash(viewed[0]) == helm_render.card_hash(helm_render.local_main_red_cards()[0]) \
        != first, viewed
    store = mr.root() / "cards.json"
    saved = store.read_text()
    store.write_text("{not json")
    peer_row = {"key": "peer1", "repo": "/x/other", "host": "studio", "suite": "bash s.sh", "brief": "/b", "cleared": False}
    cards = helm_render.local_main_red_cards([peer_row])
    assert {c["title"] for c in cards} == {"main red: host card store unreadable", "main is red on studio: bash s.sh"}, cards
    store.write_text(saved)
    # a landing's main-red stall hides behind its repo's shown card only
    stall = {"lander_road": "main-red", "repo": repo.name, "host": "laptop", "title": "x", "column": "c", "class": "S5",
             "action": "raise", "rule": "r", "since": 10**10, "evidence": [], "branch": "claude/laptop/b-one"}
    other = dict(stall, repo="elsewhere")
    sibling = dict(stall, branch="claude/laptop/b-two")   # same repo and host, its own card not shown
    with patch.object(sys.modules["stalls"] if "stalls" in sys.modules else __import__("stalls"), "judge",
                      return_value={"stalls": [stall, other, sibling], "main_red": [
                          {"repo": str(repo), "host": "laptop", "branches": ["claude/laptop/b-one"]}]}), \
         patch.object(helm_render, "stall_gone", return_value=False), \
         patch("stucklib.cards", return_value=[]):
        shown, _ = helm_render.stall_cards()
    assert sorted((c.get("repo"), c.get("branch")) for c in shown) == sorted([
        (repo.name, "claude/laptop/b-two"), ("elsewhere", "claude/laptop/b-one")]), shown
import lander_tick
import stalls
rows = stalls.main_red_view(())
assert len(rows) == 1 and "diagnostics" not in rows[0]
assert rows[0]["branches"] and all(b.startswith("claude/laptop/") for b in rows[0]["branches"]), rows
assert stalls.main_red_view((repo.name,)) == []
assert lander_tick.road_cmds("main-red", str(repo))[-1][-2:] == ["--road", "main-red"]
card_wait = {"action": "wait", "rc": 3, "why": "the main-red road waits (exit 3): cut", "card_wait": True}
assert lander_tick.MAIN_RED_WAIT == mr.MAIN_RED_WAIT
assert lander_tick.bound_wait(None, {}, card_wait, 10**10, "main-red") == card_wait   # the card owns this wait
try:
    lander_tick.bound_wait(None, {}, {"action": "wait", "rc": 3, "why": "x " + mr.MAIN_RED_WAIT}, 10**10, "main-red")
    raise AssertionError("another main-red wait skipped the bound")
except AttributeError:
    pass   # it reached the bound's own reading of the tick's memory
# once the card clears, its own waits never count toward the bound: a short wait after it is no raise (the landing review)
import stalls_tick
now = 1_000_000.0
stop = {"host": "h", "repo": "r", "branch": "b", "tip": "x", "key": "k", "key_kind": "lander", "run": "r1",
        "since": now - 30 * 3600}
held = dict(stalls_tick.base_line(stop, now - 20 * 3600), **card_wait)
after = {"action": "wait", "rc": 6, "why": "the main-red road waits (exit 6): origin gate"}
assert lander_tick.bound_wait(stalls_tick.Memory([held]), stop, after, now, "main-red") == after
puts = []


def start(argv, timeout, cwd=None):
    why = af.road_main_red(t, {"gate": "main-red", "tip": tip})
    if why:
        return 3, str(why), ""
    puts.append(argv)
    return 0, "queued: fixture finish", ""


with patch.object(lander_tick, "run", side_effect=start):
    w = lander_tick.drive("main-red", {"worktree": str(repo)}, "armed", 1)
    assert w["action"] == "wait" and w.get("card_wait"), w   # read from the tool's whole text
    assert puts == []
    mr.refresh()
    assert lander_tick.drive("main-red", {"worktree": str(repo)}, "armed", 2)["action"] == "retry"
assert len(puts) == 1 and puts[0][-4:] == ["--by", "lander", "--road", "main-red"]
print("ok: helm shows one incident and the tick keeps shared-card waits off owner escalation")
PY
# the saved Actions examples and checkout/tools/suite reader, here and from a folder with no repository, workflow or protection file around them
D="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$T/alone/fixtures/ci-actions"
cp "$D/ci_examples.py" "$D/test_main_red_ci.py" "$D/test_ci_log.py" "$M/bin/ci_log.py" "$M/bin/check_compare.py" "$T/alone/"
cp -R "$D/fixtures/ci-actions/." "$T/alone/fixtures/ci-actions/"
for at in "$D" "$T/alone"; do
  (cd "$at" && PYTHONDONTWRITEBYTECODE=1 python3 -B test_main_red_ci.py)
  (cd "$at" && PYTHONDONTWRITEBYTECODE=1 python3 -B test_ci_log.py)
done
echo "ok: the saved Actions attempts, logs and checkout/tools/suite reader replay with and without the repository around them"
# audited workflow, setup and shard profiles (park-wakes-redo S45, S46): real definitions here, public fixture blobs alone
mkdir -p "$T/alone-profile/fixtures/ci-actions"
cp "$M/bin/ci_profile_table.py" "$M/bin/ci_profile.py" "$M/bin/ci_log.py" "$M/bin/check_compare.py" "$D/ci_examples.py" "$D/test_ci_profile.py" "$T/alone-profile/"
cp -R "$D/fixtures/ci-actions/." "$T/alone-profile/fixtures/ci-actions/"
# at once: each reads its own folder and writes only temp folders of its own
(cd "$D" && PYTHONDONTWRITEBYTECODE=1 exec python3 -B test_ci_profile.py) > "$T/profile-here.out" 2>&1 & here=$!
r=0; (cd "$T/alone-profile" && PYTHONDONTWRITEBYTECODE=1 python3 -B test_ci_profile.py) || r=1
wait "$here" || r=1
here=""
cat "$T/profile-here.out"; [ "$r" = 0 ]
echo "ok: audited workflow profiles replay on the real definitions, or refuse them as unaudited, and on public fixtures alone"
