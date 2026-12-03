"""sheep's Codex trust and the session start's hooks heal (hooks-everywhere, 2026-11-28), run by sheep_trust.sh.

Every path is under the suite's HOME (sheep_trust.sh's $T/home); Codex is codex_app_server_stub.py ($SHEEP_CODEX),
whose trust store stands for config.toml's hooks.state. No network, no real Codex.
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
HOME = Path(os.environ["HOME"])
for need in ("SHEEP_CODEX", "SHEEP_GATE", "XDG_STATE_HOME"):
    if not os.environ.get(need):
        sys.exit(f"sheep_trust.py: {need} is unset — run it through sheep_trust.sh")
sys.path.insert(0, str(D.parents[1] / "regatta" / "tests"))
import own_config  # noqa: E402

# sessionpipe's config.json is written, torn and removed below: its homes are judged too, and a SESSIONPIPE_CONFIG
# (a builder's reporting environment pins the live one) refuses outright, as sheep_trust.sh unsets it
if os.environ.get("SESSIONPIPE_CONFIG"):
    sys.exit("sheep_trust.py: SESSIONPIPE_CONFIG is set — run it through sheep_trust.sh")
own_config.own(str(HOME.parent), "sheep_trust.sh",
               extra=("XDG_STATE_HOME", "STUB_LOG", "XDG_CONFIG_HOME", "SESSIONPIPE_STATE"))
sys.argv = ["sheep"]
ld = importlib.machinery.SourceFileLoader("sheep", str(D.parent / "bin" / "sheep"))
s = importlib.util.module_from_spec(importlib.util.spec_from_loader("sheep", ld))
sys.modules["sheep"] = s
ld.exec_module(s)

fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}: expected [{want}] got [{got}]")
        fails += 1


LOG = Path(os.environ["STUB_LOG"])


def writes():
    try:
        return LOG.read_text().split().count("config/batchWrite")
    except OSError:
        return 0


def store():
    try:
        return json.loads((HOME / ".codex" / "stub-trust.json").read_text())
    except (OSError, ValueError):
        return {}


G = os.environ["SHEEP_GATE"]
L = HOME / "sessionpipe-hook"
L.write_text("#!/bin/sh\n")
L.chmod(0o755)
(HOME / ".claude" / "projects").mkdir(parents=True)
(HOME / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
    {"type": "command", "command": f'python3 "{G}" "{L}" claude-code Stop'}]}]}}) + "\n")
(HOME / ".codex").mkdir()
CX = HOME / ".codex" / "hooks.json"
CX.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "orca codex"}]}]}}) + "\n")
seed = s.seed_command()
GUARD = 'python3 -I -c "import x" "/r/modules/lighthouse/hooks/vendor_hook.py" codex guards'

print("codex_trust: regatta's entries only, through Codex")
check(len(s.gate_harness("codex", CX, False, seed)[0]), 12, "gate writes our 12 entries beside Orca's")
keys, lines = s.codex_trust(CX, extra=[])
check((len(keys), len(store()), writes()), (12, 12, 1), "12 of ours trusted in one batch write; Codex's store holds them")
check(any("trusted 12 of regatta's" in x for x in lines) and any("1 other Codex hook entry not reviewed" in x for x in lines),
      True, "the lines say what was trusted, and that Orca's entry stays the owner's")
check(all(not k.endswith(":session_start:0:0") for k in store()), True, "Orca's entry is never trusted here")
keys, lines = s.codex_trust(CX, extra=[])
check((keys, writes()), ([], 1), "a second run trusts nothing and writes nothing")

print("a guard put in front moves every PreToolUse key: both go stale, both are ours")
c = json.loads(CX.read_text())
c["hooks"]["PreToolUse"].insert(0, {"matcher": "", "hooks": [{"type": "command", "command": GUARD, "timeout": 30}]})
CX.write_text(json.dumps(c) + "\n")
before = {h["key"].split(":", 1)[1]: h["trustStatus"] for h in s.codex_hooks(CX) if h["eventName"] == "PreToolUse"}
check(sorted(before.values()), ["modified", "untrusted"], "the stub reads the moved entries as Codex would")
keys, _ = s.codex_trust(CX, extra=[])
check(len(keys), 1, "without vendor-hooks' command, only sheep's moved entry is trusted")
keys, _ = s.codex_trust(CX, extra=[GUARD])
check(len(keys), 1, "with it (codex_extra's road), the guard is trusted too")
c = json.loads(CX.read_text())
c["hooks"]["Stop"][0]["hooks"][0]["command"] += " --edited"
CX.write_text(json.dumps(c) + "\n")
keys, lines = s.codex_trust(CX, extra=[GUARD])
check((keys, any("2 other" in x for x in lines)), ([], True), "an entry of ours someone edited is no longer ours to trust")
c["hooks"]["Stop"][0]["hooks"][0]["command"] = c["hooks"]["Stop"][0]["hooks"][0]["command"][:-len(" --edited")]
CX.write_text(json.dumps(c) + "\n")
s.codex_trust(CX, extra=[GUARD])

print("codex_owed: a changed file is asked of Codex again, with no Codex started to tell")
check(s.codex_owed(CX), 0, "the bytes last left reviewed: nothing owed")
CX.write_text(json.dumps(json.loads(CX.read_text()), indent=2) + "\n")
check(s.codex_owed(CX), 1, "the same entries rewritten: owed until Codex is asked")
s.codex_trust(CX, extra=[GUARD])
check(s.codex_owed(CX), 0, "…and settled by a trust that found nothing to do")

print("a Codex that refuses or ignores the write")
c = json.loads(CX.read_text())
c["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 6
CX.write_text(json.dumps(c) + "\n")
os.environ["STUB_REFUSE"] = "write"
lines = s.trust_lines(CX, False)
check((lines[0].startswith("Codex's review not recorded (codex app-server refused"), s.codex_trust_due()), (True, False),
      "a refused write is said, and stamped: no retry at every start for an hour")
del os.environ["STUB_REFUSE"]
os.environ["STUB_IGNORE"] = "write"
try:
    s.codex_trust(CX, extra=[GUARD])
    check("trusted", "refused", "a write Codex did not apply is refused")
except s.Refused as exc:
    check("still reads 1 of ours untrusted" in str(exc), True, "a write Codex did not apply is refused, read back")
del os.environ["STUB_IGNORE"]
os.environ["SHEEP_CODEX"] = str(HOME / "no-codex-here")
try:
    s.codex_trust(CX, extra=[GUARD])
    check("ran", "refused", "no CLI")
except s.Refused as exc:
    check("did not start" in str(exc), True, "no Codex CLI: refused, one line")
os.environ["SHEEP_CODEX"] = str(D / "codex_app_server_stub.py")
s.codex_trust(CX, extra=[GUARD])
check(s.trust_stamp().exists(), False, "a trust that went through clears the failure stamp")

print("hooks_heal: a login dir never hooked is gated at a session start, where the rule allows")
s.codex_extra = lambda: [GUARD]
dark = HOME / ".claude-acct-a"
(dark / "projects").mkdir(parents=True)
(dark / "settings.json").write_text("{}\n")
check(len(s.hook_totals()[4]), 1, "a login dir with no entries reads dark")
s.heal_refusal = lambda: "this node serves confidential scope sec: its sessions stay here"
lines = s.hooks_heal()
check((len(lines), "none written" in lines[0], (dark / "settings.json").read_text()), (1, True, "{}\n"),
      "a scope node's refusal: one line, nothing written")
real_unread = s.policy_unread
s.policy_unread = lambda: True
s.heal_refusal = lambda: None
lines = s.hooks_heal()
check((len(lines), "private policy does not read" in lines[0], (dark / "settings.json").read_text()), (1, True, "{}\n"),
      "an unread private policy: nothing written")
s.policy_unread = real_unread
w0 = writes()
lines = s.hooks_heal()
cfg = json.loads((dark / "settings.json").read_text())
check((s.counts(s.survey(cfg))["gated"], len(s.hook_totals()[4])), (len(s.EVENTS), 0),
      "allowed: every event gated in that dir, nothing dark")
check(any(".claude-acct-a/settings.json" in x and "changed" in x for x in lines), True, "one line names the file it changed")
check(writes(), w0, "an untouched Codex file whose bytes were last trusted starts no trust")
check(s.hooks_heal(), [], "a second start is quiet")
CX.write_text(json.dumps(json.loads(CX.read_text()), indent=1) + "\n")
lines = s.hooks_heal()
check((len(lines), "trusted" in "".join(lines), "1 other Codex hook entry not reviewed" in "".join(lines)), (1, False, True),
      "a changed Codex file whose entries all hash the same: Codex asked, none of ours to trust, Orca's still named")
check(s.codex_owed(CX), 0, "…and the new bytes recorded")
c = json.loads(CX.read_text())
c["hooks"]["SessionStart"].reverse()
CX.write_text(json.dumps(c) + "\n")
lines = s.hooks_heal()
check(any("trusted 1 of regatta's" in x for x in lines), True, "a reorder (the guard-and-gate swap): trusted at the start")
s.codex_trust_failed("probe")
c["hooks"]["SessionStart"].reverse()
CX.write_text(json.dumps(c) + "\n")
w0 = writes()
check((s.hooks_heal(), writes()), ([], w0), "within an hour of a failed trust, a start leaves Codex alone")


print("review fixes (hooks-everywhere's landing review)")
def unstamp():
    if s.trust_stamp().exists():
        s.trust_stamp().unlink()


unstamp()
c = json.loads(CX.read_text())
c["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 8
CX.write_text(json.dumps(c) + "\n")
os.environ["STUB_NOTE"] = "1"
t0 = __import__("time").monotonic()
keys, _ = s.codex_trust(CX, extra=[GUARD])
check((len(keys), __import__("time").monotonic() - t0 < 5), (1, True),
      "a notification in the same write as an answer: the answer is read at once, not at the deadline")
del os.environ["STUB_NOTE"]
w0 = writes()
LOG.write_text("")
CX.write_text(json.dumps(json.loads(CX.read_text()), indent=3) + "\n")
s.codex_trust(CX, extra=[GUARD])
check(LOG.read_text().split().count("initialize"), 1, "one trust is one app-server: list, write and list back")
for shape, word in (("nohash", "no `key` or `currentHash`"), ("elsewhere", "listed none")):
    os.environ["STUB_LIST"] = shape
    CX.write_text(json.dumps(json.loads(CX.read_text()), indent=2) + "\n")
    try:
        s.codex_trust(CX, extra=[GUARD])
        check("trusted", "refused", f"hooks/list {shape}")
    except s.Refused as exc:
        check(word in str(exc), True, f"hooks/list {shape}: refused, never read as trusted")
    lines = s.trust_lines(CX, False)
    # a shape not read may pass with the next answer; Codex listing none of the file lasts, held until the file changes
    check((lines[0].startswith("Codex's review not recorded"), s.codex_owed(CX) > 0), (True, shape == "nohash"),
          f"  …and through trust_lines a refusal, stamped, the file {'still owed' if shape == 'nohash' else 'held'}")
    del os.environ["STUB_LIST"]
    unstamp()
s.codex_trust(CX, extra=[GUARD])
c = json.loads(CX.read_text())
c["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"] = 31
CX.write_text(json.dumps(c) + "\n")
keys, lines = s.codex_trust(CX, extra=[])
check((s.trust_stamp().exists(), s.codex_owed(CX) > 0, any("guard" in x for x in lines)), (True, True, True),
      "vendor-hooks' command unread: its guard left, no mark, stamped, said")
unstamp()
s.codex_trust(CX, extra=[GUARD])
check(s.codex_owed(CX), 0, "an entry of ours Codex was asked about and could not trust settles once marked")

print("the heal's write road keeps the backoff, and gate-unfixable entries never send a start down it")
GEM = HOME / ".gemini" / "settings.json"
GEM.parent.mkdir(exist_ok=True)
GEM.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": f'"{L}" gemini Stop'}]}]}}) + "\n")
check(s.hook_totals()[0]["ungated"] > 0, True, "a bare Gemini CLI entry reads ungated")
w0 = writes()
check(s.hooks_heal(), [], "…and alone sends no start down the write road")
GEM.unlink()
dark2 = HOME / ".claude-acct-b"
(dark2 / "projects").mkdir(parents=True)
(dark2 / "settings.json").write_text("{}\n")
c = json.loads(CX.read_text())
c["hooks"]["Stop"][0]["hooks"][0]["timeout"] = 7
CX.write_text(json.dumps(c) + "\n")
s.codex_trust_failed("probe")
LOG.write_text("")
lines = s.hooks_heal()
check((len(s.hook_totals()[4]), LOG.read_text().split().count("initialize")), (0, 0),
      "a dark dir within the hour of a failed trust: gated, and no Codex started")
unstamp()

print("an ungated entry the heal gates names a private session the outbox holds, for forget-private")
c = json.loads((HOME / ".claude" / "settings.json").read_text())
cmd = c["hooks"]["Stop"][0]["hooks"][0]["command"]
c["hooks"]["Stop"][0]["hooks"][0]["command"] = f'"{L}" claude-code Stop'
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
real_private = s.private_sessions
s.private_sessions = lambda: [("claude-code/x", "private scope")]
lines = s.hooks_heal()
check((any("gated Stop" in x for x in lines), any("1 private session in the outbox" in x and "forget-private" in x
                                                   for x in lines)), (True, True),
      "gated again, and the private session named with the verb that forgets it")
again = s.hooks_heal()
check((len(again), "1 private session in the outbox" in "".join(again), "/sheep forget-private" in "".join(again)),
      (1, True, True), "…a later start names it again, by a path that runs, until the outbox is clean")
s.private_sessions = lambda: []
check((s.hooks_heal(), s.forget_stamp().exists()), ([], False), "…and once forgotten, nothing, the stamp gone")
s.private_sessions = real_private

print("finish review: a torn login dir stops no heal, and a write that stops part way leaves the forget named")
torn = HOME / ".claude-acct-torn"
(torn / "projects").mkdir(parents=True)
(torn / "settings.json").write_text("{torn")
darkb = HOME / ".claude-acct-torn-b"
(darkb / "projects").mkdir(parents=True)
(darkb / "settings.json").write_text("{}\n")
c["hooks"]["Stop"][0]["hooks"][0]["command"] = f'"{L}" claude-code Stop'
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
s.private_sessions = lambda: [("claude-code/x", "private scope")]
lines = s.hooks_heal()
check((any(".claude-acct-torn/settings.json: not touched" in x for x in lines), len(s.hook_totals()[4]),
       s.counts(s.survey(json.loads((HOME / ".claude" / "settings.json").read_text())))["ungated"],
       any("forget-private" in x for x in lines)), (True, 0, 0, True),
      "the torn dir named, every other dir gated, the private session named")
check(s.forget_stamp().exists(), True, "…the forget's stamp kept")
s.forget_stamp().unlink()
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
real_write = s.write_hooks


def stops(*a, **k):
    raise OSError("stopped part way")


s.write_hooks = stops
try:
    s.hooks_heal()
    check("ran", "raised", "a write that stops part way")
except OSError:
    pass
s.write_hooks = real_write
check(s.forget_stamp().exists(), True, "a write that stops part way still leaves the forget's stamp")
check(any("forget-private" in x for x in s.hooks_heal()), True, "…so the next start names the private session")
s.private_sessions = lambda: []
s.hooks_heal()
check(s.forget_stamp().exists(), False, "…and once forgotten, the stamp goes")
s.private_sessions = real_private
(torn / "settings.json").write_text("{}\n")
s.hooks_heal()
check(len(s.hook_totals()[4]), 0, "the mended dir is gated at the next start")
print("a notify beside an unreadable Codex file cancels no real ungated entry")
good = CX.read_text()
CX.write_text("{not json")
(HOME / ".codex" / "config.toml").write_text(
    'notify = ["node", "/x/sessionpipe-hook", "codex"]\n' + (HOME / ".codex" / "config.toml").read_text())
c["hooks"]["Stop"][0]["hooks"][0]["command"] = f'"{L}" claude-code Stop'
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
s.private_sessions = lambda: []
s.hooks_heal()
check(s.counts(s.survey(json.loads((HOME / ".claude" / "settings.json").read_text())))["ungated"], 0,
      "the Claude entry is gated though Codex's file does not read")
s.private_sessions = real_private
CX.write_text(good)

print("the mark covers config.toml's review records and the Codex CLI, not hooks.json's bytes alone")
unstamp()
s.codex_trust(CX, extra=[])
check(s.codex_owed(CX), 0, "trusted and marked: nothing owed")
toml = HOME / ".codex" / "config.toml"
kept_toml, kept_store = toml.read_text(), (HOME / ".codex" / "stub-trust.json").read_text()
toml.write_text("")
(HOME / ".codex" / "stub-trust.json").write_text("{}")
check(s.codex_owed(CX), 1, "config.toml's records lost, hooks.json unchanged: owed again")
w0 = writes()
lines = s.hooks_heal()
check((writes() > w0, any("trusted" in x for x in lines), s.codex_owed(CX)), (True, True, 0),
      "…and the next start trusts them again, then marks")
copy = HOME / "codex-new"
copy.write_bytes(Path(os.environ["SHEEP_CODEX"]).read_bytes() + b"\n# another release\n")
copy.chmod(0o755)
real_codex = os.environ["SHEEP_CODEX"]
os.environ["SHEEP_CODEX"] = str(copy)
check(s.codex_owed(CX), 1, "another Codex CLI (a release that may hash otherwise): owed again")
os.environ["SHEEP_CODEX"] = real_codex
check(s.codex_owed(CX), 0, "…the same CLI back: settled")
real_bin = s.codex_bin
s.codex_bin = lambda: None
check(s.codex_owed(CX), 0, "a caller that finds no Codex CLI (a bare PATH) judges the files alone: settled, no line")
check(s.hooks_heal(), [], "…and its start says nothing and asks nothing")
s.codex_bin = real_bin
CX.chmod(0)
if not os.access(CX, os.R_OK):   # root reads anything: the case is the unprivileged caller's
    check(s.codex_owed(CX), 0, "a marked hooks.json that no longer reads: nothing owed, no app-server at each start")
CX.chmod(0o644)

print("gate's dry run starts no Codex")
n0 = LOG.read_text().split().count("initialize")
CX.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "orca codex"}]}]}}) + "\n")
out = []
s.write_hooks(True, out.append)
check((LOG.read_text().split().count("initialize"), any("Codex would be asked" in x for x in out)), (n0, True),
      "a dry run that would rewrite Codex's file says Codex would be asked, and starts none")
CX.write_text(good)

print("a Codex CLI that will not start leaves SIGPIPE as the caller had it")
import signal  # noqa: E402
before_sig = signal.signal(signal.SIGPIPE, signal.SIG_DFL)
os.environ["SHEEP_CODEX"] = str(HOME / "no-such-codex")
try:
    with s.CodexRpc(HOME / ".codex"):
        pass
except s.Refused:
    pass
os.environ["SHEEP_CODEX"] = real_codex
check(signal.getsignal(signal.SIGPIPE), signal.SIG_DFL, "a refused start restores nothing it never changed")
signal.signal(signal.SIGPIPE, before_sig)

print("an app-server that dies after its list is a refusal, never a signal")
die = HOME / "codex-dies"
die.write_text("#!/usr/bin/env python3\n"
               "import json, os, subprocess, sys\n"
               f"p = subprocess.Popen([sys.executable, {real_codex!r}, 'app-server'], stdin=subprocess.PIPE, "
               "stdout=subprocess.PIPE, text=True)\n"
               "for line in sys.stdin:\n"
               "    m = json.loads(line)\n"
               "    if 'id' not in m:\n"
               "        continue\n"
               "    p.stdin.write(line); p.stdin.flush()\n"
               "    sys.stdout.write(p.stdout.readline()); sys.stdout.flush()\n"
               "    if m.get('method') == 'hooks/list':\n"
               "        os.close(0)\n"
               "        sys.exit(0)\n")
die.chmod(0o755)
toml.write_text("")
(HOME / ".codex" / "stub-trust.json").write_text("{}")
import subprocess  # noqa: E402
r = subprocess.run([sys.executable, str(D.parent / "bin" / "sheep"), "trust"], capture_output=True, text=True,
                   env=dict(os.environ, SHEEP_CODEX=str(die)), timeout=60)
check((r.returncode, "not trusted" in r.stdout), (1, True), "`sheep trust` says not trusted and exits 1")
toml.write_text(kept_toml)
(HOME / ".codex" / "stub-trust.json").write_text(kept_store)

print("the fourth landing's review: update_check turned off, an undecodable mark, a relative CODEX_HOME")
cfg_file = s.config_file()
cfg_file.parent.mkdir(parents=True, exist_ok=True)
cfg_file.write_text(json.dumps({"update_check": True}) + "\n")
c = json.loads((HOME / ".claude" / "settings.json").read_text())
c["hooks"]["Stop"][0]["hooks"][0]["command"] = f'"{L}" claude-code Stop'
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
s.private_sessions = lambda: []
lines = s.hooks_heal()
kept = json.loads(cfg_file.read_text())
check((any("gated Stop" in x for x in lines), kept.get("update_check"), "machine" in kept,
       any("config: set" in x for x in lines)), (True, False, True, True),
      "a heal that gates an entry turns sessionpipe's update_check off, as gate does, and says so")
check(any("config:" in x for x in s.hooks_heal()), False, "…once: a later start leaves the config alone")
cfg_file.write_text("{torn")
c["hooks"]["Stop"][0]["hooks"][0]["command"] = f'"{L}" claude-code Stop'
(HOME / ".claude" / "settings.json").write_text(json.dumps(c) + "\n")
lines = s.hooks_heal()
check((any("gated Stop" in x for x in lines), any("update_check not turned off" in x for x in lines),
       cfg_file.read_text()), (True, True, "{torn"),
      "an unreadable config: the entry still gated, the config untouched and named")
s.private_sessions = real_private
cfg_file.unlink()
mark = s.trusted_mark(CX)
mark.parent.mkdir(parents=True, exist_ok=True)
mark.write_bytes(b"\xff\xfe\x00bad")
try:
    check(s.codex_owed(CX) >= 1, True, "an undecodable mark reads as no mark: owed, never a raise")
except ValueError as exc:
    check(f"raised {exc!r}", "owed", "an undecodable mark reads as no mark")
mark.unlink()
here = os.getcwd()
os.chdir(HOME)
os.environ["CODEX_HOME"] = ".codex"
try:
    got = s.codex_rpc(Path(".codex"), [("hooks/list", {"cwds": [str(HOME)]})])[0]
    check(len(got["data"][0]["hooks"]) > 0, True, "a relative CODEX_HOME reaches the same hooks.json the caller read")
except s.Refused as exc:
    check(f"refused: {exc}", "listed", "a relative CODEX_HOME")
finally:
    del os.environ["CODEX_HOME"]
    os.chdir(here)
# a linked .codex folder and no CODEX_HOME: Codex keys its review by the link's spelling, so the app-server is handed none
linked = HOME.parent / "linked-home"
(HOME.parent / "codex-target").mkdir()
(HOME.parent / "codex-target" / "hooks.json").write_text(CX.read_text())
linked.mkdir()
(linked / ".codex").symlink_to(HOME.parent / "codex-target")
real_home = os.environ["HOME"]
os.environ["HOME"] = str(linked)
try:
    got = s.codex_rpc(linked / ".codex", [("hooks/list", {"cwds": [str(linked)]})])[0]["data"][0]["hooks"]
    check((len(got) > 0, all(h["key"].startswith(str(linked / ".codex" / "hooks.json")) for h in got)), (True, True),
          "a linked .codex folder with no CODEX_HOME: the keys name the link, as the owner's own codex looks them up")
finally:
    os.environ["HOME"] = real_home

print("round 2's fixes (hooks-everywhere's landing review): a lasting refusal is said once, no seed asks nothing")
def inits():
    return LOG.read_text().split().count("initialize")


unstamp()
os.environ["STUB_LIST"] = "elsewhere"
CX.write_text(json.dumps(json.loads(CX.read_text()), indent=4) + "\n")
first = s.trust_lines(CX, False)
unstamp()   # the hour's backoff has passed
i0 = inits()
check((first[0].startswith("Codex's review not recorded"), s.hooks_heal(), inits()), (True, [], i0),
      "Codex listing none of the file: said once, and a start past the hour asks Codex nothing")
CX.write_text(json.dumps(json.loads(CX.read_text()), indent=1) + "\n")
check(s.codex_owed(CX) > 0, True, "…until the file changes")
TOML = CX.parent / "config.toml"
toml_was = TOML.read_text() if TOML.exists() else None
TOML.write_text((toml_was or "") + "\n[features]\nhooks = false\n")
lines = s.trust_lines(CX, False)
check(any("hooks are off" in x for x in lines) and not any("then /hooks" in x for x in lines), True,
      "Codex's hooks feature off: said so, never the /hooks instruction")
if toml_was is None:
    TOML.unlink()
else:
    TOML.write_text(toml_was)
del os.environ["STUB_LIST"]
unstamp()
s.codex_trust(CX, extra=[GUARD])
check(s.held_mark(CX).exists(), False, "a trust that passes takes the held mark away")
s.trusted_mark(CX).unlink()
real_seed = s.seed_command
s.seed_command = lambda: None
i0 = inits()
try:
    check((s.codex_owed(CX) > 0, s.hooks_heal(), inits()), (True, [], i0),
          "no Claude dir hooked: a Codex file owed only by its missing mark is never asked about")
finally:
    s.seed_command = real_seed
body = CX.read_text()
CX.write_text(json.dumps({"hooks": {"Stop": [{"hooks": 5}]}}) + "\n")
lines = s.trust_lines(CX, False)
check(any("TypeError" in x for x in lines), False, "a malformed group in hooks.json is never blamed on Codex's answer")
CX.write_text(body)
unstamp()

print("round 3's fixes: a seed with shell is never trusted unattended, a passing error answer is no lasting one")
s.seed_command = lambda: f'"{L}"; echo injected; "{L}"'
try:
    try:
        s.codex_wanted()
        check("trusted", "lasting", "a seed carrying shell")
    except s.Lasting as exc:
        check("not a bare sessionpipe-hook" in str(exc), True,
              "a seed carrying shell is refused for good, as builder_hooks refuses it: left to the owner's /hooks")
finally:
    s.seed_command = real_seed
(HOME / ".codex" / "stub-trust.json").write_text("{}\n")   # Codex forgot every review: all of ours owed
if s.held_mark(CX).exists():
    s.held_mark(CX).unlink()
os.environ["STUB_REFUSE"] = "write"   # the stub's -32000: a server error, not a request Codex cannot take
try:
    lines = s.trust_lines(CX, False)
finally:
    del os.environ["STUB_REFUSE"]
check((lines[0].startswith("Codex's review not recorded (codex app-server refused"), s.held_mark(CX).exists(),
       s.codex_owed(CX) > 0), (True, False, True),
      "a server error answer is stamped for the hour, never held: the file stays owed")
CX.write_text(body)
unstamp()

print("the cap round's fixes: the installed gate only, a fix anywhere in config.toml releases a hold, -32600 with data passes")
alt = HOME.parent / "alt-gate" / "sheep_gate.py"
alt.parent.mkdir()
alt.write_text(Path(G).read_text())
real_gate, s.GATE = s.GATE, alt
try:
    try:
        s.codex_wanted()
        check("trusted", "lasting", "a gate other than the installed one")
    except s.Lasting as exc:
        check("not the installed sheep_gate.py" in str(exc), True,
              "entries behind a gate other than the installed one are never trusted unattended, as builder_hooks refuses")
finally:
    s.GATE = real_gate


def clear_held():
    if s.held_mark(CX).exists():
        s.held_mark(CX).unlink()


TOML = CX.parent / "config.toml"
for refuse, held, label in (("list-unknown", True, "a Codex that does not know hooks/list (-32600, no data): held"),
                            ("validate", False, "a config write Codex will not validate (-32600 with data): only the hour")):
    clear_held()
    unstamp()
    (HOME / ".codex" / "stub-trust.json").write_text("{}\n")
    os.environ["STUB_REFUSE"] = refuse
    try:
        s.trust_lines(CX, False)
    finally:
        del os.environ["STUB_REFUSE"]
    check((s.held_mark(CX).exists(), s.codex_owed(CX) == 0), (held, held), label)
toml_was = TOML.read_text() if TOML.exists() else ""
TOML.write_text(toml_was + "\n[features]\nhooks = true\n")
check(s.codex_owed(CX) > 0, True, "a held refusal is asked again once config.toml changes outside its review records")
TOML.write_text(toml_was)
clear_held()
unstamp()
for m in (s.held_mark(CX), s.trusted_mark(CX)):
    if m.exists():
        m.unlink()

sys.exit(1 if fails else 0)
