#!/usr/bin/env bash
# Tests for bin/scopes: the registry's faults (a repo in no scope or two, an unknown key, a twin
# as anchor, two scopes on one file, a scope only a glob fills), globs, the folder order (the
# anchor first, twins last, layer always), `write` (paths relative to the file, a folder missing
# here left out, the worktree folders VS Code added kept, undeclared settings dropped, other keys
# kept, a retired file moved aside and a tracked one only named), `of`/`anchor` from a worktree
# path, and `check` on this checkout's own repos.json — the part that fails when a repo is added
# to the registry without a scope.
#   bash modules/wharf/tests/test_scopes.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B6)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
# `scopes set --confidential` runs lighthouse's drive-limits apply, and the LIVE cases below set a copy of this
# Mac's registry with its real config dir: on a Mac with a Drive login that would limit that scope's real
# folders. Off for the whole suite; the cases of the step turn it on with a config of their own.
export REGATTA_DRIVE_LIMITS=off
# drive-limits' inputs the caller's shell may export: a case that runs it must never reach this login's Keychain or Drive
unset PUBLISH_DRIVE PUBLISH_STATE DRIVE_LIMITS_TOKEN_FILE DRIVE_LIMITS_API DRIVE_LIMITS_TOKEN_URL DRIVE_LIMITS_AUTH_URL \
  DRIVE_LIMITS_TOKENINFO_URL
export DRIVE_LIMITS_GCLOUD=   # gcloud's own login is drive-limits' second source: never this Mac's

python3 - "$B" "$T" <<'EOF' || fails=$((fails+1))
import contextlib, importlib.machinery, importlib.util, io, json, os, subprocess, sys
from pathlib import Path
from unittest.mock import patch
B, T = Path(sys.argv[1]), Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("scopes", str(B / "scopes"))
s = importlib.util.module_from_spec(importlib.util.spec_from_loader("scopes", loader))
loader.exec_module(s)
s.LAYER = "layer"  # the registry's own repo, as LAYER reads it from where the file sits

fails = 0
def check(cond, label):
    global fails
    print(("  ok   " if cond else "  FAIL ") + label)
    fails += not cond

repos = {"layer": {}, "a": {}, "b": {}, "c/x": {}, "c/zig-1": {}, "oss/a": {"twin_of": "a"}}
good = {"coding": {"file": "coding.code-workspace", "repos": ["layer"]},
        "work": {"file": "work.code-workspace", "repos": ["a", "b", "oss/a"]},
        "other": {"file": "c/other.code-workspace", "repos": ["c/x", "*zig*"], "settings": {"k": 1}}}
check(s.faults(repos, good) == [], "every repo in one scope, a glob included: no fault")
check(s.members(good["other"], repos) == ["c/x", "c/zig-1"], "a glob adds the keys it matches, after the named ones")
check(s.members({"repos": ["*nothing*", "a"]}, repos) == ["a"], "a glob matching nothing adds nothing")
f = s.faults(repos, {k: v for k, v in good.items() if k != "other"})
check(any("c/x is in no scope" in x for x in f), "a repo in no scope is named")
f = s.faults(repos, {**good, "dup": {"file": "d.code-workspace", "repos": ["a"]}})
check(any("a is in two scopes" in x for x in f), "a repo in two scopes is named")
f = s.faults(repos, {**good, "dup": {"file": "d.code-workspace", "repos": ["x", "*zig*"]}})
check(any("c/zig-1 is in two scopes" in x for x in f), "…also when a glob puts it there")
f = s.faults(repos, {**good, "ghost": {"file": "g.code-workspace", "repos": ["nope"]}})
check(any("names nope" in x for x in f), "a key the registry lacks is named")
f = s.faults(repos, {**good, "work": {"file": "work.code-workspace", "repos": ["oss/a", "a", "b"]}})
check(any("anchor oss/a is a twin" in x for x in f), "a twin as a scope's anchor is refused")
f = s.faults(repos, {**good, "work": {"file": "coding.code-workspace", "repos": ["a", "b", "oss/a"]}})
check(any("would both write coding.code-workspace" in x for x in f), "two scopes on one file are named")
f = s.faults(repos, {**good, "globs": {"file": "z.code-workspace", "repos": ["*q*"]}})
check(any("must name its anchor outright" in x for x in f), "a scope only a glob fills has no anchor: refused")
f = s.faults(repos, {**good, "other": {"file": "c/other.code-workspace", "repos": ["*zig*", "c/x"]}})
check(any("scope other's first entry must name its anchor outright" in x for x in f),
      "a scope whose first entry is a glob is refused, though it names a repo later")
f = s.faults(repos, {**good, "work": {**good["work"], "settings": {"git.branchProtection": ["x"]}}})
check(any("declares git.branchProtection, which hooks/sync.py owns" in x for x in f),
      "declaring git.branchProtection is refused: hooks/sync.py owns it")
f = s.faults(repos, {**good, "nofile": {"repos": ["q"]}})
check(any("scope nofile has no file" in x for x in f), "a scope with no file is named")

check(s.folders(good["work"], repos) == ["a", "b", "oss/a", "layer"], "the anchor first, the twin last, then the layer")
check(s.folders(good["coding"], repos) == ["layer"], "atlas-like: the layer listed once")

check(s.load_jsonc('{"a": "http://x//y", /* c */ "b": [1, 2,], // t\n}') == {"a": "http://x//y", "b": [1, 2]},
      "load_jsonc: comments and trailing commas go, a // inside a string stays")

# a fixture ~/projects: layer, a, b, c/x (no c/zig-1 on this Mac), a worktree of a
P = T / "projects"
for d in ("layer", "a", "b", "c/x", "oss/a"):
    (P / d).mkdir(parents=True)
    subprocess.run(["git", "-C", str(P / d), "init", "-q", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(P / d), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "init"], check=True)
subprocess.run(["git", "-C", str(P / "a"), "worktree", "add", "-q", str(P / "a/.claude/worktrees/t"), "-b", "t"], check=True)
check(s.resolve(str(P / "a/.claude/worktrees/t"), repos, P) == "a", "a worktree path resolves to its repo")
check(s.resolve(str(P / "c/x"), repos, P) == "c/x", "a nested repo path resolves to its key")
check(s.resolve(str(T), repos, P) is None, "a path in no repo resolves to nothing")

none = s.Opened()  # nothing open: the fixture never asks the live VS Code
# the file there now: VS Code added two worktree folders (one gone since), the owner a setting, a launch key
(P / "c").mkdir(exist_ok=True)
(P / "c/other.code-workspace").write_text(json.dumps({
    "folders": [{"path": "x"}, {"path": "x/.claude/worktrees/gone"}, {"path": "../a/.claude/worktrees/t"}],
    "settings": {"undeclared": True}, "launch": {"v": 1}}))
names = {"layer": "layer (Atlas)"}
out = s.write(repos, good, names, P, False, opened=none)
body = s.load_jsonc((P / "c/other.code-workspace").read_text())
check([f["path"] for f in body["folders"]] == ["x", "../a/.claude/worktrees/t", "../layer"],
      "write: paths relative to the file, the live worktree folder kept right after the anchor (the home repo's"
      " script's order), the gone one dropped, layer last")
check(any("c/zig-1 is not on this Mac" in l for l in out), "…a repo not cloned here left out, with a note")
check(body["folders"][2]["name"] == "layer (Atlas)", "…folder_names give the display name")
check(body["settings"] == {"k": 1}, "…settings exactly as declared: an undeclared one dropped")
check(body["launch"] == {"v": 1}, "…another top-level key kept")
check(json.loads((P / "work.code-workspace").read_text())["folders"][0]["path"] == "a",
      "…plain JSON, no comment: the home repo's script and sync.py parse it strictly")
check([f["name"] for f in json.loads((P / "work.code-workspace").read_text())["folders"]] == ["a", "b", "oss/a", "layer (Atlas)"],
      "…a twin is named by its full key, never a second 'a'")
again = s.write(repos, good, names, P, False, opened=none)
check(again and all("is not on this Mac" in l for l in again), "a second write changes nothing (only the notes again)")
live = s.opened_now
def asked():
    raise AssertionError("VS Code asked")
s.opened_now = asked
try:
    s.write(repos, good, names, P, False)
    check(True, "…and asks VS Code nothing: `code --status` only once a file would change")
except AssertionError:
    check(False, "…and asks VS Code nothing: `code --status` only once a file would change")
s.opened_now = live
before = (P / "work.code-workspace").read_text()
(P / "work.code-workspace").write_text("{}")
check(any("would write work" in l for l in s.write(repos, good, names, P, True, opened=none)) and
      (P / "work.code-workspace").read_text() == "{}", "--dry-run says, writes nothing")

(P / "work.code-workspace").write_text(before)

# the other writers' marks survive: sync.py's lock list kept, another tool's formatting no rewrite
d = json.loads(before)
d["settings"]["git.branchProtection"] = ["claude/x"]
(P / "work.code-workspace").write_text(json.dumps(d))  # compact, ASCII-escaped: the home repo's script's way
out = s.write(repos, good, names, P, False, opened=none)
check(not any("work.code-workspace" in l and "wrote" in l for l in out),
      "content unchanged in another format: not rewritten")
d["settings"]["stray"] = 1
(P / "work.code-workspace").write_text(json.dumps(d))
s.write(repos, good, names, P, False, opened=none)
check(json.loads((P / "work.code-workspace").read_text())["settings"] == {"git.branchProtection": ["claude/x"]},
      "a rewrite drops an undeclared setting and keeps sync.py's git.branchProtection")

# a write made while `code --status` ran (VS Code, sync.py's indicator) is never written over
d["settings"]["stray"] = 2
(P / "work.code-workspace").write_text(json.dumps(d))
theirs = json.dumps({**d, "settings": {**d["settings"], "git.branchProtection": ["claude/y"]}})
class Racing:
    def holds(self, p):
        p.write_text(theirs)
        return None
out = s.write(repos, good, names, P, False, opened=Racing())
check((P / "work.code-workspace").read_text() == theirs and any("changed while this run read it" in l for l in out),
      "a file written while VS Code was asked is left as the other writer wrote it, and said")

# the exclude line is a gitignore pattern: a name holding one of its specials is escaped and matches
E = T / "esc"
subprocess.run(["git", "init", "-q", "-b", "main", str(E)], check=True)
(E / "sec[1] *.code-workspace").write_text("{}")
line = s.exclude(E / "sec[1] *.code-workspace", False)
r = subprocess.run(["git", "-C", str(E), "status", "--porcelain"], capture_output=True, text=True)
check(line and line.startswith("excluded") and r.stdout == "",
      "exclude: `[`, `*` and a space escaped, so git ignores the very file")

# only: the scopes a session may write (write --from); the rest untouched
(P / "work.code-workspace").unlink()
(P / "coding.code-workspace").unlink()
out = s.write(repos, good, names, P, False, opened=none, only={"coding"})
check((P / "coding.code-workspace").exists() and not (P / "work.code-workspace").exists(),
      "only: the named scope written, another left alone")
s.write(repos, good, names, P, False, opened=none)

# a scope file whose folder is not on this Mac: a note, no traceback, the rest still written
gone = {**good, "far": {"file": "nowhere/far.code-workspace", "repos": ["zz"]}}
out = s.write({**repos, "zz": {}}, gone, names, P, False, opened=none)
check(any("nowhere/far.code-workspace" in l and "no file written" in l for l in out), "a missing folder for the file: noted, skipped")

# anchor: the file's own first folder when it exists, else the first declared repo on this Mac
check(s.anchor_of(good["work"], repos, P) == Path(os.path.realpath(P / "a")), "anchor: the file's first folder")
(P / "c/other.code-workspace").write_text(json.dumps({"folders": [{"path": "../b"}]}))
check(s.anchor_of(good["other"], repos, P) == Path(os.path.realpath(P / "b")),
      "…a file left with another first folder (a refused write) says what the window has")
check(s.anchor_of({"file": "none.code-workspace", "repos": ["zz", "a"]}, {**repos, "zz": {}}, P) == P / "a",
      "…no file: the first declared repo that is on this Mac")

# windows: a repo's own window that is not a scope, registry-driven and deployed as a scope file is
WA = P / "a/aw.code-workspace"
wins = {"a/aw.code-workspace": {"folders": ["a", "layer", "gone"], "settings": {"k": 2}}}
known = {"gone"}   # a guarded name in no `repos`, not cloned here
check(s.faults(repos, good, wins, known) == [], "windows: an anchor that is a repo, a repo, a guarded name: no fault")
out = s.write(repos, good, names, P, False, opened=none, windows=wins)
w = json.loads(WA.read_text())
check([f["path"] for f in w["folders"]] == [".", "../layer"] and w["folders"][0]["name"] == "a"
      and w["folders"][1]["name"] == "layer (Atlas)", "window write: the file's own repo as `.`, paths relative to it, display names as a scope file's")
check(w["settings"] == {"k": 2}, "…its settings passed through")
check(any("gone is not on this Mac" in l and "a/aw.code-workspace" in l for l in out),
      "…a folder not cloned here left out, named in the output")
ign = subprocess.run(["git", "-C", str(P / "a"), "check-ignore", "-q", "aw.code-workspace"])
check(ign.returncode == 0 and any(l.startswith("excluded /aw.code-workspace") for l in out)
      and not any("aw.code-workspace" in l for l in subprocess.run(
          ["git", "-C", str(P / "a"), "status", "--porcelain"], capture_output=True, text=True).stdout.splitlines()),
      "…and kept out of its repo's git by .git/info/exclude")
text0 = WA.read_text()
out = s.write(repos, good, names, P, False, opened=none, windows=wins)
check(WA.read_text() == text0 and not any(l.startswith(("wrote", "excluded")) for l in out)
      and (P / "a/.git/info/exclude").read_text().count("/aw.code-workspace") == 1,
      "…a second write changes nothing: no rewrite, the exclude line not repeated")
# VS Code added a worktree folder and sync.py its lock list: kept, whatever a later write changes
d = json.loads(text0)
WT = ".claude" + "/worktrees"   # spelt in two so the public scrub's scratch-path rule does not read a fixture folder as a leak
d["folders"].insert(1, {"path": WT + "/t"})
d["folders"].insert(2, {"path": WT + "/gone"})
d["settings"]["git.branchProtection"] = ["claude/x"]
WA.write_text(json.dumps(d))
wins2 = {"a/aw.code-workspace": {"folders": ["a", "layer", "gone"], "settings": {"k": 3}}}
s.write(repos, good, names, P, False, opened=none, windows=wins2)
w = json.loads(WA.read_text())
check([f["path"] for f in w["folders"]] == [".", WT + "/t", "../layer"]
      and w["settings"] == {"k": 3, "git.branchProtection": ["claude/x"]},
      "…a rewrite keeps the worktree folder VS Code added (the gone one dropped) and sync.py's git.branchProtection")
o = s.write(repos, good, names, P, True, opened=none, windows={"a/aw.code-workspace": {"folders": ["a"]}})
check(any("would write a/aw.code-workspace" in l for l in o) and json.loads(WA.read_text())["settings"] == {"k": 3, "git.branchProtection": ["claude/x"]},
      "…--dry-run says, writes nothing")
# a window with a first folder VS Code has open is refused as a scope file is
o = s.write(repos, good, names, P, False, opened=s.Opened(None, None, running=True),
            windows={"a/aw.code-workspace": {"folders": ["layer", "a"]}})
check(any(l.startswith("✗ a/aw.code-workspace not written") for l in o), "…its first folder never changes under an open window")

def wf(w, k=known, sc=good, rp=repos):
    return s.faults(rp, sc, w, k)
f = wf({"a/aw.code-workspace": {"folders": ["zz", "a"]}})
check(any("anchor zz is not a repo" in x for x in f), "check: a window whose anchor is no repo is named")
f = wf({"a/aw.code-workspace": {"folders": ["oss/a"]}})
check(any("anchor oss/a is a twin" in x for x in f), "…an anchor that is a twin")
f = wf({"a/aw.code-workspace": {"folders": ["a", "nope"]}})
check(any("names nope, which is neither in repos.json nor guarded" in x for x in f), "…a folder in the registry nowhere and not guarded")
f = wf({"coding.code-workspace": {"folders": ["layer"]}})
check(any("is also scope coding's file" in x for x in f), "…a window on a scope's file")
f = wf({"b/aw.code-workspace": {"folders": ["a"]}})
check(any("does not sit inside its anchor a" in x for x in f), "…a file outside its anchor's folder")
f = wf({"a/aw.txt": {"folders": ["a"]}})
check(any("is not a .code-workspace file" in x for x in f), "…a file not named as a workspace")
f = wf({"a/aw.code-workspace": {"folders": ["a", "*zig*", "b", "b"]}})
check(any("a glob" in x for x in f) and any("names b twice" in x for x in f), "…a glob, a folder named twice")
f = wf({"a/aw.code-workspace": {"folders": ["a"], "settings": {"git.branchProtection": []}}})
check(any("declares git.branchProtection, which hooks/sync.py owns" in x for x in f), "…settings declaring what sync.py owns")
f = wf({"a/aw.code-workspace": {"folders": []}}) + wf({"a/aw.code-workspace": {"folders": ["a"], "settings": 1}}) + wf([1])
check(len(f) == 3, "…no folders, settings not an object, windows not an object")
secret = {**good, "sec": {"file": "sec/sec.code-workspace", "repos": ["c/x"], "confidential": True}}
rp2 = {**repos}
good2 = {k: (v if k != "other" else {**v, "repos": ["*zig*"]}) for k, v in secret.items()}
f = s.faults(rp2, good2, {"a/aw.code-workspace": {"folders": ["a", "c/x"]}}, known)
check(any("window a/aw.code-workspace holds c/x, a repo of confidential scope sec" in x for x in f),
      "…a window holding a confidential scope's repo is refused, the scope named")
check(not any("holds" in x for x in s.faults(rp2, good2, {"a/aw.code-workspace": {"folders": ["a", "b"]}}, known)),
      "…and one holding open repos only is not")

# retired: an untracked file moves aside; one tracked in git is only named
(P / "old.code-workspace").write_text("{}")
(P / "a/a.code-workspace").write_text("{}")
subprocess.run(["git", "-C", str(P / "a"), "add", "a.code-workspace"], check=True)
out = s.write(repos, good, names, P, False, ["old.code-workspace", "a/a.code-workspace", "never.code-workspace"], none)
check(not (P / "old.code-workspace").exists() and any(P.glob(".scopes-retired/*/old.code-workspace")),
      "a retired file moves into .scopes-retired/<date>/")
check((P / "a/a.code-workspace").exists() and any("tracked in git" in l for l in out),
      "a retired file tracked in git stays, named")

# a file a VS Code window has open is never moved, nor rewritten with a new first folder (2026-10-15:
# moving the open regatta.code-workspace crashed its window's extension host and nine sessions)
STATUS = ("    0\t 10\t 1106\twindow [1] (Orca stat… — atlas (Workspace) — claude-x)\n"
          "    0\t 10\t 1107\twindow [2] (venture (Workspace) — claude-x)\n"
          "    0\t 10\t 1108\twindow [3] (notes.md — writing — claude-x)\n")
STORE = {"windowsState": {"lastActiveWindow": {"workspaceIdentifier": {"configURIPath": "file://" + str(P / "my%20old.code-workspace")}},
                          "openedWindows": [{"folder": "file:///x"}]}}
o = s.Opened(STATUS, STORE)
check(o.names == {"atlas", "venture"}, "code --status: a window's workspace by its title; a folder window is none")
check(bool(o.holds(P / "my old.code-workspace")) and bool(o.holds(P / "c/venture.code-workspace"))
      and not o.holds(P / "writing.code-workspace"),
      "open by storage.json's path (URI-decoded) or by a window title; anything else is not")
check(bool(s.Opened(None, None, running=True).holds(P / "x.code-workspace")),
      "VS Code running, neither readable: every file counts as open")
check(bool(s.Opened(None, STORE, running=True).holds(P / "x.code-workspace")),
      "VS Code running, `code --status` unreadable, storage.json read: still blind (a snapshot misses new windows)")
check(not s.Opened(None, None, running=False).holds(P / "x.code-workspace"), "VS Code not running: nothing is open")

(P / "my old.code-workspace").write_text("{}")
out = s.write(repos, good, names, P, False, ["my old.code-workspace"], o)
check((P / "my old.code-workspace").exists() and any("not retired" in l and "crash" in l for l in out),
      "an open retired file stays where it is, refused with the reason")
(P / "old2.code-workspace").write_text("{}")
check(any("would move" in l for l in s.write(repos, good, names, P, True, ["old2.code-workspace"], none)),
      "…a closed one still moves")

# rewrites of an open file: first folder unchanged is fine (windows 1 and 3 survived); changed is refused
held = s.Opened(None, {"windowsState": {"openedWindows": [
    {"workspaceIdentifier": {"configURIPath": "file://" + str(P / "work.code-workspace")}}]}})
(P / "work.code-workspace").write_text(json.dumps({"folders": [{"path": "a"}], "settings": {"old": 1}}))
out = s.write(repos, good, names, P, False, (), held)
check("wrote work.code-workspace" in out and '"old"' not in (P / "work.code-workspace").read_text(),
      "an open file whose first folder stays is rewritten")
(P / "work.code-workspace").write_text(json.dumps({"folders": [{"path": "b"}, {"path": "a"}]}))
(P / "coding.code-workspace").unlink()
out = s.write(repos, good, names, P, False, (), held)
check(any("work.code-workspace not written: its first folder would change" in l for l in out)
      and json.loads((P / "work.code-workspace").read_text())["folders"][0]["path"] == "b",
      "an open file whose first folder would change is left as it is, refused")
check("wrote coding.code-workspace" in out, "…the other scopes still go")

# confidential (knowledge-layers D3): the flag's type, the login's, and a flagged anchor's memory/
f = s.faults(repos, {**good, "work": {**good["work"], "confidential": "yes", "login": ""}})
check(any("work's confidential is 'yes', not true or false" in x for x in f)
      and any("work's login is '', not an account label" in x for x in f), "a flag that is no bool, a login that is no label: named")
flagged = {**good, "work": {**good["work"], "confidential": True, "login": "w"}}
check(s.faults(repos, flagged) == [], "a scope flagged true with a login: no fault in the list itself")
bad, notes = s.confidential_faults(repos, flagged, P)
check(len(bad) == 1 and "confidential scope work's anchor a has no memory/" in bad[0],
      "a confidential scope whose anchor is here without memory/ fails")
def ga(*args):
    subprocess.run(["git", "-C", str(P / "a"), "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "core.hooksPath=/dev/null", *args], check=True, capture_output=True)
subprocess.run(["git", "init", "-q", str(P / "a")], check=True)
excl = P / "a/.git/info/exclude"; excl.parent.mkdir(exist_ok=True); keep = excl.read_text() if excl.exists() else ""
excl.write_text(keep + "memory/\n"); (P / "a/.gitignore").write_text("memory/\n")
bad, notes = s.confidential_faults(repos, flagged, P)
check(len(bad) == 1 and notes == [], "…ignored only by this Mac's info/exclude or an uncommitted .gitignore: still the fault")
ga("add", ".gitignore"); ga("commit", "-qm", "ignore memory/")
bad, notes = s.confidential_faults(repos, flagged, P)
check(bad == [] and any("anchor a has no memory/ yet (git-ignored" in n for n in notes),
      "…absent but ignored by the committed .gitignore (a fresh clone of an init-made home): a note, not a fault")
(P / "a/inner").mkdir()
check(s.committed_ignores(P / "a/inner", "memory/x") is False and s.committed_ignores(P / "a", "memory/x"),
      "…a plain folder inside a checkout never reads the enclosing repo's .gitignore (round 2 of the landing review)")
(P / "a/inner").rmdir()
ga("rm", "-q", ".gitignore"); ga("commit", "-qm", "unignore"); excl.write_text(keep)
(P / "a/memory").mkdir()
check(s.confidential_faults(repos, flagged, P) == ([], []), "…with memory/ it passes")
bad, notes = s.confidential_faults({**repos, "zz": {}}, {"far": {"file": "f.code-workspace", "repos": ["zz"], "confidential": True}}, P)
check(bad == [] and any("anchor zz is not on this Mac" in n for n in notes), "…an anchor not cloned here is a note, not a fault")
check(s.confidential_faults(repos, good, P) == ([], []), "an open scope's anchor needs no memory/")

# set: one scope's object edited in the text, the layout kept, proved by parsing back
TEXT = ('{\n  "repos": {"a": {}, "b": {}},\n  "scopes": {\n'
        '    "one": {"file": "one.code-workspace", "repos": ["a"]},\n'
        '    "two": {\n      "file": "two.code-workspace",\n      "repos": ["b"],\n      "settings": {"k": 1}\n    }\n'
        '  },\n  "tail": [1,\n           2]\n}\n')
t1 = s.set_key(TEXT, "one", "confidential", True)
check('"one": {"confidential": true, "file"' not in t1 and '"repos": ["a"], "confidential": true}' in t1
      and t1.count("\n") == TEXT.count("\n"), "set on a one-line object: the pair at its end, one line still")
BRACE = '{"scopes": {"two": {"file": "x",\n          "repos": ["b"]\n  }}}\n'
check(s.set_key(s.set_key(BRACE, "two", "confidential", True), "two", "confidential", None) == BRACE,
      "set then unset on an object whose first key sits on its brace line: byte for byte")
t2 = s.set_key(s.set_key(TEXT, "two", "confidential", True), "two", "login", "w")
check('\n      "login": "w",\n      "confidential": true,\n      "file"' in t2, "…on a multi-line object: a line each, at its keys' indent")
check(json.loads(t2)["scopes"]["two"] == {"login": "w", "confidential": True, "file": "two.code-workspace",
                                         "repos": ["b"], "settings": {"k": 1}}, "…and parses to exactly that")
check(s.set_key(s.set_key(t1, "one", "confidential", None), "one", "login", None) == TEXT
      and s.set_key(s.set_key(t2, "two", "login", None), "two", "confidential", None) == TEXT,
      "--open and --no-login take the pairs out again: the text byte for byte")
check(s.set_key(t1, "one", "confidential", False) != t1 and json.loads(s.set_key(t1, "one", "confidential", False))["scopes"]["one"]["confidential"] is False,
      "a value already there is replaced in place")
try:
    s.set_key(TEXT, "nope", "confidential", True)
    check(False, "an unknown scope is refused")
except ValueError as e:
    check("no scope nope" in str(e), "an unknown scope is refused")
R = T / "reg.json"
R.write_text(TEXT)
out = s.set_flags(R, "one", True, "w")
check(out[0].startswith("wrote") and "[x] one — login w" in out[0], "set_flags: writes and says what it now is")
check(s.set_flags(R, "one", True, "w")[0].endswith("unchanged"), "…a second time: unchanged")
s.set_flags(R, "one", False, drop_login=True)
check(R.read_text() == TEXT, "…--open --no-login: the file as it was")
check(s.set_flags(R, "one", True, dry=True)[0].startswith("would write") and R.read_text() == TEXT, "…--dry-run writes nothing")

# Sheep policy: exercise the real CLI and its registry write, with no live config or service.
cfg = T / "sheep-config"
(cfg / "regatta").mkdir(parents=True)
(cfg / "regatta/projects").write_text(str(P))
(P / "a/memory").mkdir(exist_ok=True)
env = dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(R))
def sheep_cli(*args):
    return subprocess.run([sys.executable, str(B / "scopes"), *args], env=env, capture_output=True, text=True)

R.write_text(TEXT)
r = sheep_cli("set", "one", "--confidential", "--sheep-publish", "pages", "--sheep-team", "t-work")
block = {"publish": "pages", "team": "t-work"}
expected = json.loads(TEXT)
expected["scopes"]["one"].update(confidential=True, sheep=block)
check(r.returncode == 0 and json.loads(R.read_text()) == expected and "sheep pages on t-work" in r.stdout,
      "sheep set: confidential and pages/Team in one write; other scope and keys kept, no account")
saved = R.read_text()
check(sheep_cli("check").returncode == 0, "sheep check: a complete confidential block passes")
check(sheep_cli("set", "one", "--sheep-publish", "pages", "--sheep-team", "t-work").returncode == 0
      and R.read_text() == saved, "sheep set again: byte for byte unchanged")
check(sheep_cli("set", "one", "--sheep-publish", "all", "--sheep-team", "t-next", "--dry-run").returncode == 0
      and R.read_text() == saved, "sheep dry-run: no write")
check(sheep_cli("set", "one", "--sheep-publish", "all", "--sheep-team", "t-next").returncode == 0
      and json.loads(R.read_text())["scopes"]["one"]["sheep"] == {"publish": "all", "team": "t-next"},
      "sheep set: switch publish and Team together")
before_status = R.read_text()
check(sheep_cli("set", "one", "--sheep-publish", "status", "--sheep-team", "t-next").returncode == 0
      and json.loads(R.read_text())["scopes"]["one"]["sheep"] == {"publish": "status", "team": "t-next"}
      and sheep_cli("check").returncode == 0,
      "sheep set: status is a publish value, and check passes it")
R.write_text(before_status)
saved = R.read_text()
for args in (("--sheep-publish", "pages"), ("--sheep-team", "t-work"),
             ("--sheep-publish", "pages", "--sheep-team"),
             ("--sheep-publish", "pages", "--sheep-team", "--open"),
             ("--sheep-publish", "pages", "--sheep-team", "t-work", "--no-sheep"),
             ("--sheep-publish", "all", "--sheep-publish", "pages", "--sheep-team", "t-work"),
             ("--sheep-publish", "pages", "--sheep-team", "t-work", "--sheep-team", "t-next"),
             ("--sheep-account", "acct-a")):
    r = sheep_cli("set", "one", *args)
    check(r.returncode == 2 and R.read_text() == saved, "sheep arguments refused without a write: " + " ".join(args))
for args in (("--open",), ("--sheep-publish", "unknown", "--sheep-team", "t-work"),
             ("--sheep-publish", "pages", "--sheep-team", ""),
             ("--sheep-publish", "pages", "--sheep-team", "two words")):
    r = sheep_cli("set", "one", *args)
    check(r.returncode != 0 and R.read_text() == saved, "sheep invalid change leaves file intact: " + " ".join(args))
r = sheep_cli("set", "two", "--sheep-publish", "pages", "--sheep-team", "t-work")
check(r.returncode == 1 and R.read_text() == saved, "sheep set on an open scope refused")
check("add --confidential" in r.stdout + r.stderr, "  and the refusal names --confidential, the flag that fixes it")
r = sheep_cli("set", "one", "--open", "--sheep-publish", "pages", "--sheep-team", "t-work")
check(r.returncode != 0 and R.read_text() == saved and "drop --open" in r.stdout + r.stderr,
      "  with --open typed, the refusal says drop --open")
r = sheep_cli("set", "one", "--open")
check(r.returncode != 0 and "--no-sheep removes the block" in r.stdout + r.stderr,
      "--open on a scope with a block still names --no-sheep")
check(sheep_cli("set", "one", "--login", "acct-b").returncode == 0
      and json.loads(R.read_text())["scopes"]["one"]["sheep"] == {"publish": "all", "team": "t-next"},
      "an unrelated set keeps the sheep block")
R.write_text(saved)
for change, message in (({"confidential": False}, "requires a confidential scope"),
                        ({"sheep": {"publish": "unknown", "team": "t-work"}}, "publish must be pages, status or all"),
                        ({"sheep": {"publish": "pages"}}, "team must be a nonempty team slug"),
                        ({"sheep": None}, "must be an object")):
    bad = json.loads(saved)
    bad["scopes"]["one"].update(change)
    R.write_text(json.dumps(bad))
    r = sheep_cli("check")
    check(r.returncode == 1 and message in r.stdout, "sheep check refuses: " + message)
R.write_text(saved)
check(sheep_cli("set", "one", "--no-sheep").returncode == 0
      and "sheep" not in json.loads(R.read_text())["scopes"]["one"]
      and sheep_cli("check").returncode == 0, "--no-sheep removes the block and check passes")
R.write_text(saved)
check(sheep_cli("set", "one", "--no-sheep", "--open").returncode == 0 and R.read_text() == TEXT,
      "--open --no-sheep round-trips the registry byte for byte")

# The council allowlist (the owner, 2026-11-16): --council-arm PROVIDER=LOGIN, merged per provider; --no-council
R.write_text(TEXT)
check(sheep_cli("set", "one", "--confidential").returncode == 0, "council: the scope made confidential first")
saved = R.read_text()
r = sheep_cli("set", "one", "--council-arm", "codex=acct-c", "--council-arm", "antigravity=acct-g")
check(r.returncode == 0 and json.loads(R.read_text())["scopes"]["one"]["council"] == {"codex": "acct-c", "antigravity": "acct-g"}
      and "council antigravity on acct-g, codex on acct-c" in r.stdout, "council: two arms in one write, the line says them")
check(sheep_cli("check").returncode == 0, "council: check passes the key")
r = sheep_cli("set", "one", "--council-arm", "codex=acct-d")
check(r.returncode == 0 and json.loads(R.read_text())["scopes"]["one"]["council"] == {"codex": "acct-d", "antigravity": "acct-g"},
      "council: one provider replaced, the other kept")
kept = R.read_text()
for args in (("--council-arm",), ("--council-arm", "codex"), ("--council-arm", "claude=acct-c"), ("--council-arm", "codex="),
             ("--council-arm", "codex=a", "--council-arm", "codex=b"), ("--council-arm", "codex=a", "--no-council"),
             ("--no-council", "--no-council")):
    r = sheep_cli("set", "one", *args)
    check(r.returncode == 2 and R.read_text() == kept, "council arguments refused without a write: " + " ".join(args))
r = sheep_cli("set", "one", "--open")
check(r.returncode == 1 and R.read_text() == kept and "`scopes set one --no-council` removes the key" in r.stderr,
      "council: --open of an allowlisted scope refused, naming --no-council")
r = sheep_cli("set", "two", "--council-arm", "codex=acct-c")
check(r.returncode == 1 and R.read_text() == kept and "this one is open" in r.stderr, "council: an open scope refused")
for bad_key, message in (({"council": {"codex": "acct-c"}, "confidential": None}, "this one is open"),
                         ({"council": {"claude": "x"}}, "not an object of codex and antigravity"),
                         ({"council": {}}, "not an object of codex and antigravity")):
    bad = json.loads(kept)
    bad["scopes"]["one"].update(bad_key)
    bad["scopes"]["one"] = {k: v for k, v in bad["scopes"]["one"].items() if v is not None}
    R.write_text(json.dumps(bad))
    r = sheep_cli("check")
    check(r.returncode == 1 and message in r.stdout, "council: check refuses: " + message)
# a confidential scope named guarded reads as the guarded list's mark (fix round 1, finding 3): never made so here
bad = json.loads(kept)
bad["scopes"]["guarded"] = bad["scopes"].pop("two")
R.write_text(json.dumps(bad))
named = R.read_text()
r = sheep_cli("set", "guarded", "--confidential")
check(r.returncode == 1 and R.read_text() == named and "may not be named guarded" in r.stderr,
      "council: a scope named guarded is never made confidential, nothing written")
bad["scopes"]["guarded"]["confidential"] = True
R.write_text(json.dumps(bad))
named = R.read_text()
r = sheep_cli("set", "guarded", "--council-arm", "codex=acct-c")
check(r.returncode == 1 and R.read_text() == named and "may not be named guarded" in r.stderr,
      "council: …nor, made so by hand, allowlisted")
r = sheep_cli("check")
check(r.returncode == 1 and "scope guarded: a confidential scope may not be named guarded" in r.stdout,
      "council: check names a confidential scope called guarded")
gi = list(bad["scopes"]).index("guarded") + 1
answers = iter(["%d acct-x" % gi, ""])
s.configure(R, ask=lambda _: next(answers), show=lambda _: None)
check(json.loads(R.read_text())["scopes"]["guarded"].get("login") == "acct-x",
      "council: configure's login-only edit of it goes through, as set --login does (the landing review)")
R.write_text(named)
check(sheep_cli("set", "guarded", "--open").returncode == 0, "council: --open of it still goes through")
R.write_text(kept)
check(sheep_cli("set", "one", "--no-council").returncode == 0 and R.read_text() == saved,
      "council: --no-council removes the key, the file as it was")

# ops_mode (the issue loop's S6, R7): how far a fix branch lands by itself; the key's one writer, the owner's alone.
# The cases run with the caller's markers taken out of the child's environment, each refusal case putting one back
MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "LIGHTHOUSE_DESK")
owner_env = {k: v for k, v in env.items() if k not in MARKS}
def ops_cli(*args, extra=None):
    return subprocess.run([sys.executable, str(B / "scopes"), *args], env=dict(owner_env, **(extra or {})),
                          capture_output=True, text=True)
R.write_text(TEXT)
r = ops_cli("set", "two", "--ops-mode", "dnd")
check(r.returncode == 0 and json.loads(R.read_text())["scopes"]["two"]["ops_mode"] == "dnd" and "ops_mode dnd" in r.stdout,
      "ops_mode: set dnd on an open scope, the line says it")
check(ops_cli("check").returncode == 0, "ops_mode: check passes dnd")
r = ops_cli("set", "two", "--ops-mode", "yolo")
check(r.returncode == 0 and json.loads(R.read_text())["scopes"]["two"]["ops_mode"] == "yolo", "ops_mode: the owner's raise to yolo")
kept = R.read_text()
for mark in MARKS:
    for v in ("dnd", "yolo"):
        r = ops_cli("set", "two", "--ops-mode", v, extra={mark: "1"})
        check(r.returncode == 1 and R.read_text() == kept and "the owner's to write" in r.stderr,
              "ops_mode: %s refused under %s, a lowering too, nothing written" % (v, mark))
r = ops_cli("set", "two", "--ops-mode", "dnd", "--dry-run", extra={"CLAUDE_UNATTENDED": "dispatch"})
check(r.returncode == 1 and R.read_text() == kept, "ops_mode: refused unattended even as a dry run")
for args in (("--ops-mode",), ("--ops-mode", "ask"), ("--ops-mode", "--dry-run"), ("--ops-mode", "dnd", "--ops-mode", "yolo")):
    r = ops_cli("set", "two", *args)
    check(r.returncode == 2 and R.read_text() == kept, "ops_mode arguments refused without a write: " + " ".join(args))
check(ops_cli("set", "two", "--login", "acct-b").returncode == 0
      and json.loads(R.read_text())["scopes"]["two"]["ops_mode"] == "yolo", "ops_mode: an unrelated set keeps the key")
bad = json.loads(kept)
bad["scopes"]["two"]["ops_mode"] = "max"
R.write_text(json.dumps(bad))
r = ops_cli("check")
check(r.returncode == 1 and "scope two's ops_mode is 'max', not dnd or yolo" in r.stdout, "ops_mode: check names a value that does not read")
# helm's raise_refusal is asked besides (the rule every mode writer asks); a rule that will not load refuses
class Helm:
    @staticmethod
    def raise_refusal(old, new, environ=None):
        return "helm refused %s over %s" % (new, old)
with patch.object(s.common, "tool", return_value=Path("/x/helmlib.py")), patch.object(s.common, "load_source", return_value=Helm):
    check(s.ops_mode_refusal("dnd", "yolo", environ={}) == "helm refused yolo over dnd", "ops_mode_refusal: helm's raise_refusal answers")
    check(s.ops_mode_refusal("max", "yolo", environ={}) == "helm refused yolo over None", "  an old value that does not read is passed as none")
with patch.object(s.common, "tool", return_value=Path("/x/helmlib.py")), patch.object(s.common, "load_source", side_effect=OSError):
    check(s.ops_mode_refusal(None, "dnd", environ={}) == "helm's raise_refusal could not be asked (OSError)", "  a helm that will not load refuses")
with patch.object(s.common, "tool", return_value=None):
    check(s.ops_mode_refusal(None, "yolo", environ={}) is None, "  no helm here: the owner's write goes through")
R.write_text(TEXT)

# What scope_sheep reads as no Team is configuration, said by check (docs/sheep-scope-rule-2026-11-07.md S2)
H = T / "sheep-home"; H.mkdir()
sb = {"publish": "pages", "team": "t-work"}
def sf(rp, sc, guarded=()):
    with patch.object(s.common, "PROJECTS", P):
        return s.sheep_faults(rp, sc, guarded=list(guarded), home=H)
two = {"one": {"repos": ["a"], "confidential": True, "sheep": sb}, "two": {"repos": ["b"], "confidential": True}}
check(sf({"a": {}, "b": {}}, two) == ([], []), "sheep_faults: a clean sheep scope has no line")
check(sf({"a": {}, "b": {}}, {"one": {"repos": ["a"], "confidential": True}}, guarded=["a"]) == ([], []),
      "sheep_faults: a scope with no block is not judged")
f, _ = sf({"a": {}, "b": {}}, two, guarded=["A"])
check(len(f) == 1 and "member a is guarded (A)" in f[0], "sheep_faults: a member guarded by name (case-folded) is a fault")
(P / "sheep-alias").symlink_to(P / "a", target_is_directory=True)
f, _ = sf({"a": {}, "b": {}}, two, guarded=["sheep-alias"])
check(len(f) == 1 and "member a is guarded (sheep-alias)" in f[0], "  and one whose folder a guarded link resolves to")
f, _ = sf({"a": {}, "b": {}}, {**two, "one": {**two["one"], "repos": ["a", str(P / "a")]}})
check(any("shares its folder with " + str(P / "a") in x for x in f), "sheep_faults: a key and a literal entry naming one folder")
f, _ = sf({"a": {}, "b": {}, "b/in": {}}, {**two, "one": {**two["one"], "repos": ["b/in"]}})
check(len(f) == 1 and "member b/in lies inside confidential scope two's paths" in f[0],
      "sheep_faults: a member inside another confidential scope's checkout")
f, _ = sf({"a": {}, "b": {}, "b/in": {}}, {**two, "one": {**two["one"], "repos": [str(P / "b") + "/i*"]}})
check(len(f) == 1 and "member b/in lies inside confidential scope two's paths" in f[0],
      "  and the same member taken by an absolute glob, as the hook takes it (finish review, 2026-11-09)")
f, _ = sf({"a": {}, "b": {}, "b/in": {}}, {**two, "one": {**two["one"], "repos": ["b/in"]}, "two": {"repos": ["b"]}})
check(f == [], "  an open scope's paths are no fault")
_, n = sf({"a": {}, "b": {}}, two, guarded=["gone-here"])
check(n and "guarded gone-here has no folder" in n[0], "sheep_faults: a guarded name with no folder here is a note")
R.write_text(json.dumps({"repos": {"a": {}, "b": {}}, "guarded": ["a"], "scopes": {
    "one": {"file": "one.code-workspace", "repos": ["a"], "confidential": True, "sheep": sb},
    "two": {"file": "two.code-workspace", "repos": ["b"]}}}))
r = sheep_cli("check")
check(r.returncode == 1 and "member a is guarded (a)" in r.stdout, "check: the registry's own guarded list fails a sheep member")
R.write_text(json.dumps({"repos": {"a": {}, "b": {}}, "guarded": "a", "scopes": {
    "one": {"file": "one.code-workspace", "repos": ["a"], "confidential": True, "sheep": sb},
    "two": {"file": "two.code-workspace", "repos": ["b"]}}}))
r = sheep_cli("check")
check(r.returncode == 1 and "guarded is 'a', not a list of names" in r.stdout,
      "check: a registry guarded that is no list of names fails a sheep registry")
R.write_text(TEXT)

# the yard (skipper-resilience S2): its type, a confidential scope's yard on its anchor's host, and
# set --yard alone, the other keys kept; `none` written as null, never the pair removed
f = s.faults(repos, {**good, "work": {**good["work"], "yard": 5}, "other": {**good["other"], "yard": None}})
check(any("work's yard is 5, not a host or null" in x for x in f) and not any("other's yard" in x for x in f),
      "a yard that is no host is named; null is no yard, and no fault")
hosted = {**repos, "a": {"hosts": ["laptop", "studio"]}}
check(s.faults(hosted, {**good, "work": {**good["work"], "confidential": True, "yard": "studio"}}) == [],
      "a confidential scope whose yard is a host its anchor is on: no fault")
f = s.faults(hosted, {**good, "work": {**good["work"], "confidential": True, "yard": "far"}})
check(any("confidential scope work's yard far is not a host its anchor a is on (a's hosts: laptop, studio)" in x for x in f),
      "…a yard its anchor is not on: named, with the anchor's hosts")
f = s.faults(repos, {**good, "work": {**good["work"], "confidential": True, "yard": "studio"}})
check(any("anchor a is on (a's hosts: none listed)" in x for x in f), "…an anchor with no hosts listed holds no yard")
check(s.faults(hosted, {**good, "work": {**good["work"], "yard": "far"}}) == [], "an open scope's yard is not held to its anchor's hosts")
# an anchor with no `hosts` inherits its confidential scope's berths (the core's repo_clones_on; scope-hosts-readers):
# a yard they name is on it, one they leave out is named with them, case-blind
berthed = {**good, "work": {**good["work"], "confidential": True, "berths": ["Studio"], "yard": "studio"}}
check(s.faults(repos, berthed) == [], "a yard the confidential scope's berths name, its anchor listing no hosts: no fault")
f = s.faults(repos, {**berthed, "work": {**berthed["work"], "yard": "far"}})
check(any("anchor a is on (a's inherited berths: Studio)" in x for x in f), "…a yard they leave out: named, with the berths it inherits")
check(any("anchor a is on (a's hosts: laptop)" in x for x in s.faults({**repos, "a": {"hosts": ["laptop"]}}, berthed)),
      "…an explicit hosts list still stands as written over the berths")
# a confidential scope whose repos is no list is named, and no yard is judged against that registry (the policy raises)
f = s.faults(repos, {**berthed, "work": {**berthed["work"], "yard": "far"},
                     "bad": {"file": "bad.code-workspace", "repos": "abc", "confidential": True}})
check(any("scope bad's repos is 'abc', not a list of repo keys" in x for x in f) and not any("yard far" in x for x in f),
      "…a confidential scope's repos that is no list: named, no traceback, no yard judged")
t3 = s.set_key(TEXT, "one", "yard", s.NULL)
check(json.loads(t3)["scopes"]["one"] == {"file": "one.code-workspace", "repos": ["a"], "yard": None} and '"yard": null' in t3,
      "set_key with NULL writes a null, the pair kept")
check(s.set_key(s.set_key(t3, "one", "yard", "studio"), "one", "yard", None) == TEXT, "…replaced by a host, then removed: byte for byte")
R.write_text(TEXT)
s.set_flags(R, "one", True, "w")
out = s.set_flags(R, "one", yard="studio")
d = json.loads(R.read_text())["scopes"]["one"]
check(d.get("yard") == "studio" and d.get("confidential") is True and d.get("login") == "w" and "— yard studio" in out[0],
      "set_flags --yard alone: the key written, the flag and the login kept, the yard said")
s.set_flags(R, "one", yard="none")
check(json.loads(R.read_text())["scopes"]["one"]["yard"] is None and s.set_flags(R, "one", yard="none")[0].endswith("— yard none — unchanged"),
      "…--yard none: written as null, said as none")
s.set_flags(R, "one", False, drop_login=True)
check(json.loads(R.read_text())["scopes"]["one"] == {"file": "one.code-workspace", "repos": ["a"], "yard": None},
      "…--open --no-login leave the yard as it is")
R.write_text(TEXT)

# configure: the checklist through set_flags
answers = iter(["2", "1 w", ""])
out = s.configure(R, ask=lambda _: next(answers), show=lambda _: None)
d = json.loads(R.read_text())["scopes"]
check(d["two"].get("confidential") is True and d["one"].get("login") == "w" and "confidential" not in d["one"],
      "configure: a number toggles a scope, `N LABEL` sets its login, a blank line saves")
answers = iter(["1", "q"])
before = R.read_text()
check(s.configure(R, ask=lambda _: next(answers), show=lambda _: None) == ["nothing written"] and R.read_text() == before, "…q leaves the file alone")
# A later invalid toggle must not save any earlier selection, in either order.
for order in ("1 2", "2 1"):
    R.write_text(TEXT)
    s.set_flags(R, "two", True, sheep_publish="pages", sheep_team="t-work")
    before = R.read_text()
    answers = iter([order, ""])
    try:
        s.configure(R, ask=lambda _: next(answers), show=lambda _: None)
        check(False, "configure refuses opening a scope with a sheep block")
    except ValueError as e:
        check("scopes set two --open --no-sheep" in str(e) and R.read_text() == before,
              "configure: invalid sheep toggle leaves every selection unsaved: " + order)
# The terminal command names the refusal without a traceback or a saved change.
answers = iter(["1 2", ""])
configure = s.configure
err = io.StringIO()
with patch.object(sys.stdin, "isatty", return_value=True), patch.object(s, "primary_main", return_value=None), \
        patch.object(s, "configure", side_effect=lambda path: configure(path, ask=lambda _: next(answers), show=lambda _: None)), \
        patch.object(s, "REGISTRY", R), patch.object(s, "registry", return_value=(repos, {}, {})), contextlib.redirect_stderr(err):
    rc = s.main(["configure"])
check(rc == 1 and "nothing written" in err.getvalue() and "--no-sheep" in err.getvalue()
      and "Traceback" not in err.getvalue() and R.read_text() == before,
      "configure: the terminal command reports its validation refusal, with no partial save")
R.write_text(TEXT)
answers = iter(["1 2", ""])
with patch.object(s, "write_registry", wraps=s.write_registry) as write:
    out = s.configure(R, ask=lambda _: next(answers), show=lambda _: None)
    d = json.loads(R.read_text())["scopes"]
    check(write.call_count == 1 and all(d[n]["confidential"] is True for n in ("one", "two"))
          and len(out) == 2, "configure: all valid toggles saved in one atomic write and reported")
R.write_text(TEXT)
answers = iter(["1 2", ""])
check(len(s.configure(R, ask=lambda _: next(answers), show=lambda _: None, dry=True)) == 2
      and R.read_text() == TEXT, "configure: a valid dry run leaves the registry byte for byte")
answers = iter(["1", ""])
def concurrent_answer(_):
    line = next(answers)
    if not line:
        s.set_flags(R, "two", True, sheep_publish="pages", sheep_team="t-work")
    return line
s.configure(R, ask=concurrent_answer, show=lambda _: None)
d = json.loads(R.read_text())["scopes"]
check(d["one"]["confidential"] is True and d["two"]["sheep"] == block,
      "configure: an unrelated setting written during the prompt survives Save")
R.write_text(TEXT)
answers = iter(["1", ""])
def same_answer(_):
    line = next(answers)
    if not line:
        s.set_flags(R, "one", True)
    return line
out = s.configure(R, ask=same_answer, show=lambda _: None)
check(len(out) == 1 and out[0].endswith("— unchanged") and "wrote" not in out[0],
      "configure: a toggle another writer already applied reads unchanged, never wrote")

# A freeze activated while the checklist is open must prevent its eventual save.
R.write_text(TEXT)
answers = iter(["1", ""])
frozen = False
def freeze_during_prompt(_):
    global frozen
    line = next(answers)
    if not line:
        frozen = True
    return line
err = io.StringIO()
with patch.object(sys.stdin, "isatty", return_value=True), patch.object(s, "primary_main", return_value=None), \
        patch.object(s, "config_freeze_refusal", side_effect=lambda path: "config freeze is active" if frozen else None) as probe, \
        patch.object(s, "configure", side_effect=lambda path: configure(path, ask=freeze_during_prompt, show=lambda _: None)), \
        patch.object(s, "REGISTRY", R), patch.object(s, "registry", return_value=(repos, {}, {})), \
        patch.object(s, "write_registry", wraps=s.write_registry) as write, contextlib.redirect_stderr(err):
    rc = s.main(["configure"])
check(rc == 1 and probe.call_count == 2 and write.call_count == 0 and R.read_text() == TEXT
      and "config freeze is active" in err.getvalue() and "nothing written" in err.getvalue(),
      "configure: a freeze activated during input is rechecked at Save, with no registry write")
sys.exit(1 if fails else 0)
EOF

# the CLI on a fixture registry: check fails a flagged scope whose anchor has no memory/, and
# `set <a scope> --confidential` round-trips a copy of this Mac's registry byte for byte
F="$T/cli"; mkdir -p "$F/cfg/regatta" "$F/projects/know"
echo "$F/projects" > "$F/cfg/regatta/projects"
printf '{"repos": {"know": {}, "layer": {}},\n "scopes": {"sec": {"file": "s.code-workspace", "repos": ["know"]},\n  "atlas": {"file": "a.code-workspace", "repos": ["layer"]}}}\n' > "$F/repos.json"
SC() { REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$F/repos.json" python3 "$B/scopes" "$@"; }
out=$(SC set sec --confidential --login lab 2>&1); [ $? -eq 0 ] && echo "  ok   scopes set sec --confidential --login lab" || { echo "  FAIL scopes set: $out"; fails=$((fails+1)); }
# the flag runs lighthouse's drive-limits apply for the scope (the owner, 2026-11-20); it never fails the write
NT="$F/no-token"   # a variable: the publish gate reads TOKEN…="<8 or more characters>" as a credential
out=$(REGATTA_DRIVE_LIMITS= PUBLISH_STATE="$F/pstate" DRIVE_LIMITS_TOKEN_FILE="$NT" SC set sec --confidential 2>&1)
printf '%s' "$out" | grep -q "  Drive: no Drive destination on this host" && echo "  ok   …and drive-limits apply for it: nothing publishes to Drive in this config" \
  || { echo "  FAIL set --confidential ran no drive-limits: $out"; fails=$((fails+1)); }
out=$(REGATTA_DRIVE_LIMITS=off SC set sec --confidential 2>&1)
printf '%s' "$out" | grep -q "Drive" && { echo "  FAIL REGATTA_DRIVE_LIMITS=off still ran it: $out"; fails=$((fails+1)); } || echo "  ok   REGATTA_DRIVE_LIMITS=off: not run"
out=$(REGATTA_DRIVE_LIMITS= PUBLISH_DRIVE="$F/drive" PUBLISH_STATE="$F/pstate" DRIVE_LIMITS_TOKEN_FILE="$NT" SC set sec --confidential 2>&1); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "⚠ Drive: sec's folders are not verified limited here (exit 4)" \
  && echo "  ok   a Drive destination and no login: the write stands (exit 0), the gap said" \
  || { echo "  FAIL set --confidential with no Drive login (rc $rc): $out"; fails=$((fails+1)); }
out=$(SC check 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "confidential scope sec's anchor know has no memory/"; then echo "  ok   scopes check: a flagged scope's anchor without memory/ → exit 1, named"
else echo "  FAIL scopes check should fail on know's missing memory/ (rc $rc): $out"; fails=$((fails+1)); fi
mkdir "$F/projects/know/memory"
out=$(SC check 2>&1); rc=$?
if [ $rc -eq 0 ] && printf '%s' "$out" | grep -q "confidential: sec (lab)"; then echo "  ok   …with memory/ → exit 0, the flag and login named"
else echo "  FAIL scopes check with memory/ (rc $rc): $out"; fails=$((fails+1)); fi
SC list | grep -q '^sec \[confidential, login lab\]' && echo "  ok   scopes lists the flag" || { echo "  FAIL scopes list"; fails=$((fails+1)); }
cp "$F/repos.json" "$F/before.json"
SC set sec --confidental >/dev/null 2>&1; rc1=$?; SC set sec --confidential --login --no-login >/dev/null 2>&1; rc2=$?; SC set sec >/dev/null 2>&1; rc3=$?
if [ "$rc1 $rc2 $rc3" = "2 2 2" ] && cmp -s "$F/repos.json" "$F/before.json"; then echo "  ok   scopes set: a misspelt flag, a flag as the login, no change asked → exit 2, nothing written"
else echo "  FAIL scopes set argument checks (rc $rc1 $rc2 $rc3)"; fails=$((fails+1)); fi
# --yard (skipper-resilience S2): a host lighthouse/hosts lists, or none; alone it keeps the flag
mkdir -p "$F/cfg/lighthouse"; printf 'laptop\nstudio\n' > "$F/cfg/lighthouse/hosts"
out=$(SC set sec --yard nowhere 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "nowhere is not a host .*lighthouse/hosts lists (laptop, studio)" && cmp -s "$F/repos.json" "$F/before.json"; then
  echo "  ok   scopes set --yard: a host lighthouse/hosts does not list → exit 1, named, nothing written"
else echo "  FAIL scopes set --yard nowhere (rc $rc): $out"; fails=$((fails+1)); fi
SC set sec --yard >/dev/null 2>&1; rc1=$?; SC set sec --yard --open >/dev/null 2>&1; rc2=$?
if [ "$rc1 $rc2" = "2 2" ] && cmp -s "$F/repos.json" "$F/before.json"; then echo "  ok   …--yard with no host, or a flag as its host → exit 2, nothing written"
else echo "  FAIL scopes set --yard argument checks (rc $rc1 $rc2)"; fails=$((fails+1)); fi
out=$(SC set sec --yard studio 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if s.get('yard')=='studio' and s.get('confidential') is True and s.get('login')=='lab' else 1)" "$F/repos.json"; then
  echo "  ok   scopes set sec --yard studio alone: the yard written, the flag and the login kept"
else echo "  FAIL scopes set --yard studio (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SC check 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "confidential scope sec's yard studio is not a host its anchor know is on"; then
  echo "  ok   scopes check: a confidential scope's yard its anchor is not on → exit 1, named"
else echo "  FAIL scopes check on a confidential yard off its anchor (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SC set sec --yard none 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if 'yard' in s and s['yard'] is None else 1)" "$F/repos.json" \
   && SC check >/dev/null 2>&1; then echo "  ok   …--yard none: null written, and the check passes again"
else echo "  FAIL scopes set --yard none (rc $rc): $out"; fails=$((fails+1)); fi
# a confidential scope's own node (scopes-node-yard, 2026-11-03): the core's scope_yard_hosts — its node folder
# here (`scope` and `ssh`), or this host as its node by its payload's clones; never another scope's node,
# never an open scope's; judged with the flag the same write leaves
cp "$F/repos.json" "$F/node-before.json"
yn() {   # yn LABEL WANT_RC GREP ARGS…: SC set ARGS, its rc, its output holding GREP, and the file untouched unless rc 0 and no --dry-run
  label=$1 want=$2 pat=$3; shift 3
  out=$(SC set "$@" 2>&1); rc=$?
  if [ "$rc" = "$want" ] && printf '%s' "$out" | grep -q -- "$pat" && { [ "$rc" = 0 ] || cmp -s "$F/repos.json" "$F/node-before.json"; }; then echo "  ok   $label"
  else echo "  FAIL $label (rc $rc): $out"; fails=$((fails+1)); fi
}
mkdir -p "$F/cfg/wharf-runs/nodes/sec"; echo sec > "$F/cfg/wharf-runs/nodes/sec/scope"; echo sec-agent > "$F/cfg/wharf-runs/nodes/sec/ssh"
yn "scopes set sec --yard sec-agent --dry-run: its own node folder → exit 0, the one line" 0 "^would write .*: \[x\] sec — login lab — yard sec-agent$" sec --yard sec-agent --dry-run
cmp -s "$F/repos.json" "$F/node-before.json" && echo "  ok   …--dry-run writes nothing" || { echo "  FAIL --dry-run wrote"; fails=$((fails+1)); }
yn "…an open scope naming the node → exit 1, said open, nothing written" 1 "atlas is open, and an open scope's yard is never a node" atlas --yard sec-agent
yn "…another scope's node, though the write flags it confidential → exit 1, nothing written" 1 "sec-agent is not a host .*nor a node of atlas's told here" atlas --confidential --yard sec-agent
yn "…a write that opens the scope it names the node of → exit 1" 1 "sec is open, and an open scope's yard is never a node" sec --open --yard sec-agent
yn "…an unlisted host, as before → exit 1, the scope's own node named beside the list" 1 "nowhere is not a host .*lighthouse/hosts lists (laptop, studio), nor sec's own node (sec-agent)" sec --yard nowhere
printf 'laptop\nstudio\nsec-agent\n' > "$F/cfg/lighthouse/hosts"   # the overlay may list the node too
yn "…a node lighthouse/hosts lists, for an open scope → exit 1, nothing written" 1 "atlas is open, and an open scope's yard is never a node" atlas --yard sec-agent
yn "…for another confidential scope → exit 1, nothing written" 1 "sec-agent is not a host .*nor a node of atlas's told here" atlas --confidential --yard sec-agent
yn "…for its own scope, in capitals → exit 0" 0 "yard Sec-Agent\$" sec --yard Sec-Agent --dry-run
printf 'laptop\nstudio\n' > "$F/cfg/lighthouse/hosts"
rm "$F/cfg/wharf-runs/nodes/sec/ssh"
yn "…its node folder with no ssh → exit 1, said why" 1 "nodes/sec names scope sec and no ssh" sec --yard sec-agent
echo sec-agent > "$F/cfg/wharf-runs/nodes/sec/ssh"
out=$(SC set sec --yard sec-agent 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if s.get('yard')=='sec-agent' and s.get('confidential') is True and s.get('login')=='lab' else 1)" "$F/repos.json"; then
  echo "  ok   …written: the yard the node, the flag and the login kept"
else echo "  FAIL scopes set sec --yard sec-agent (rc $rc): $out"; fails=$((fails+1)); fi
cp "$F/node-before.json" "$F/repos.json"
rm -r "$F/cfg/wharf-runs/nodes"; NK="$F/cfg/wharf-runs/node"; mkdir -p "$NK"; echo sec > "$NK/scope"; printf 'know gh/know\n' > "$NK/clones"
HN=$(REGATTA_CONFIG="$F/cfg" python3 -I -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$B/../../regatta/hooks")
yn "this host as sec's node (its payload's scope names sec) → exit 0" 0 "yard $HN\$" sec --yard "$HN" --dry-run
yn "…another confidential scope naming this node → exit 1" 1 "$HN is not a host .*nor a node of atlas's told here" atlas --confidential --yard "$HN" --dry-run
: > "$NK/scope"
yn "…a shared node (its scope empty), whatever its clones hold → exit 1" 1 "$HN is not a host .*nor a node of sec's told here" sec --yard "$HN" --dry-run
rm "$NK/scope"; printf 'layer gh/layer\n' > "$NK/clones"
yn "…an older render (clones, no scope key) carrying an open scope's repo, this host not named <scope>-agent: no node → exit 1" 1 "$HN is not a host .*nor a node of atlas's told here" atlas --confidential --yard "$HN" --dry-run
rm -r "$F/cfg/wharf-runs"
# --fence and --berth (logins-fenced-yard, 2026-12-03): a confidential scope fenced by its logins, a shared node
# added to its berths and to its repos' own hosts lists, then that node passes as its yard
FB="$F/fb.json"
printf '{"repos": {"lf-a": {"hosts": ["laptop"]}, "lf-b": {"hosts": ["laptop"]}, "lf-c": {}, "lf-d": {"hosts": []}, "opn": {}},\n "scopes": {"lf": {"file": "l", "repos": ["lf-*"], "confidential": true, "berths": ["laptop"]},\n  "lg": {"file": "g", "repos": ["opn"], "confidential": true, "login": "lab"},\n  "op": {"file": "o", "repos": []}}}\n' > "$FB"
SB() { REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$FB" python3 "$B/scopes" "$@" 2>&1; }
cp "$FB" "$F/fb-before.json"
out=$(SB set lf --fence logins --berth box-agent --dry-run); rc=$?
if [ $rc -eq 0 ] && cmp -s "$FB" "$F/fb-before.json" && printf '%s' "$out" | grep -q "fence logins — berths laptop, box-agent" \
   && printf '%s' "$out" | grep -q "repo lf-a: hosts + box-agent" && printf '%s' "$out" | grep -q "repo lf-c: no hosts list" \
   && printf '%s' "$out" | grep -q "repo lf-d: hosts \[\] (GitHub-only)"; then echo "  ok   scopes set --fence logins --berth --dry-run: each repo said, nothing written"
else echo "  FAIL --fence/--berth dry run (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SB set lf --fence logins --berth box-agent --berth-repos 'lf-a,lf-c'); rc=$?
if [ $rc -eq 0 ] && python3 - "$FB" <<'PYC'
import json, sys
d = json.load(open(sys.argv[1])); r, s = d["repos"], d["scopes"]["lf"]
sys.exit(0 if s.get("fence") == "logins" and s.get("berths") == ["laptop", "box-agent"] and r["lf-a"]["hosts"] == ["laptop", "box-agent"]
         and r["lf-b"]["hosts"] == ["laptop"] and "hosts" not in r["lf-c"] and r["lf-d"]["hosts"] == [] else 1)
PYC
then echo "  ok   …written: the fence, the berth, lf-a's hosts; lf-b outside --berth-repos, lf-c with no list, lf-d GitHub-only left"
else echo "  FAIL --fence/--berth write (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SB set lf --fence logins --berth Box-Agent --berth-repos 'lf-a,lf-c'); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "— unchanged" && echo "  ok   …again, the host in capitals: unchanged (idempotent, its own check)" \
  || { echo "  FAIL --berth again (rc $rc): $out"; fails=$((fails+1)); }
cp "$FB" "$F/fb-mid.json"
out=$(SB set op --fence logins); rc=$?
[ $rc -eq 1 ] && cmp -s "$FB" "$F/fb-mid.json" && printf '%s' "$out" | grep -q "op is open" && echo "  ok   --fence logins on an open scope: exit 1, nothing written" \
  || { echo "  FAIL --fence logins on an open scope (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lg --fence logins); rc=$?
[ $rc -eq 1 ] && cmp -s "$FB" "$F/fb-mid.json" && printf '%s' "$out" | grep -q "names a login (lab)" && echo "  ok   …on a scope with a login: exit 1, naming it" \
  || { echo "  FAIL --fence logins on a scope with a login (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --login acct-x); rc=$?
[ $rc -eq 1 ] && cmp -s "$FB" "$F/fb-mid.json" && printf '%s' "$out" | grep -q "names a login (acct-x)" && echo "  ok   …a login added to a scope fenced by its logins: exit 1" \
  || { echo "  FAIL --login on a logins-fenced scope (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set op --berth box-agent); rc=$?
[ $rc -eq 1 ] && cmp -s "$FB" "$F/fb-mid.json" && printf '%s' "$out" | grep -q "op has no berths" && echo "  ok   --berth on a scope with no berths (it inherits every host): exit 1, nothing written" \
  || { echo "  FAIL --berth with no berths (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --fence logins --yard box-agent); rc1=$?; SB set lf --fence wide >/dev/null; rc2=$?; SB set lf --berth-repos 'lf-a' >/dev/null; rc3=$?
SB set lf --berth 'a b' >/dev/null; rc4=$?
[ "$rc1 $rc2 $rc3 $rc4" = "2 2 2 2" ] && cmp -s "$FB" "$F/fb-mid.json" && echo "  ok   --fence with --yard, a bad fence, --berth-repos alone, a bad host: exit 2, nothing written" \
  || { echo "  FAIL bad --fence/--berth forms ($rc1 $rc2 $rc3 $rc4): $out"; fails=$((fails+1)); }
mkdir -p "$F/cfg/wharf-runs/nodes/box"; echo box-guest > "$F/cfg/wharf-runs/nodes/box/ssh"
out=$(SB set lf --yard box-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard box-agent" && echo "  ok   then --yard on the shared node its berths name: exit 0" \
  || { echo "  FAIL --yard on the berthed shared node (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --yard other-agent --dry-run); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "nor a shared node its berths name (box-agent)" && ! printf '%s' "$out" | grep -q "own node" \
  && echo "  ok   …another yard: refused, the berthed node named as shared, never as lf's own" \
  || { echo "  FAIL --yard other-agent beside a berthed shared node (rc $rc): $out"; fails=$((fails+1)); }
SB set lf --yard box-agent >/dev/null; cp "$FB" "$F/fb-yard.json"
out=$(SB set lf --fence hosts); rc1=$?; out2=$(SB set lf --open); rc2=$?
[ "$rc1 $rc2" = "1 1" ] && cmp -s "$FB" "$F/fb-yard.json" && printf '%s' "$out" | grep -q "yard box-agent is a shared node" \
  && printf '%s' "$out2" | grep -q -- "--yard none" && echo "  ok   with that yard written, --fence hosts and --open: exit 1, nothing written, the way out named" \
  || { echo "  FAIL --fence hosts/--open under a shared yard ($rc1 $rc2): $out / $out2"; fails=$((fails+1)); }
out=$(SB set lf --fence logins); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "— unchanged" && echo "  ok   …--fence logins, which keeps it: unchanged" \
  || { echo "  FAIL --fence logins under a shared yard (rc $rc): $out"; fails=$((fails+1)); }
SB set lf --yard none >/dev/null
out=$(SB set lf --fence hosts); out=$(SB set lf --yard box-agent --dry-run); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "nor a shared node its .berths. name" && echo "  ok   …after --fence hosts: refused, the logins road named" \
  || { echo "  FAIL --yard after --fence hosts (rc $rc): $out"; fails=$((fails+1)); }
rm -r "$F/cfg/wharf-runs"
cp "$F/before.json" "$F/repos.json"
G="$T/gitreg"; git init -q -b main "$G"; cp "$F/before.json" "$G/repos.json"
git -C "$G" add repos.json; git -C "$G" -c user.email=t@t -c user.name=t commit -q -m r
git -C "$G" worktree add -q "$T/gitreg-wt" -b claude/x
out=$(REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$G/repos.json" python3 "$B/scopes" set sec --open 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "primary checkout" && git -C "$G" diff --quiet; then echo "  ok   scopes set on a primary checkout on main → exit 1, the file untouched"
else echo "  FAIL scopes set should refuse a primary main (rc $rc): $out"; fails=$((fails+1)); fi
REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$T/gitreg-wt/repos.json" python3 "$B/scopes" set sec --open >/dev/null 2>&1 \
  && ! git -C "$T/gitreg-wt" diff --quiet && echo "  ok   …a claude/* worktree's copy is written" \
  || { echo "  FAIL scopes set on a worktree copy"; fails=$((fails+1)); }
# write --from (wharf's sync.py at every start): every open scope, a confidential one only from a
# session inside it; a file inside a git checkout goes into its .git/info/exclude, so it never dirties it
W="$T/from"; WP="$W/projects"; mkdir -p "$W/cfg/regatta"; echo "$WP" > "$W/cfg/regatta/projects"
for d in layer pub node; do git init -q -b main "$WP/$d"; done
mkdir -p "$WP/node/memory"
cat > "$WP/layer/repos.json" <<'J'
{"repos": {"layer": {}, "pub": {}, "node": {}},
 "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["layer", "pub"]},
            "sec": {"file": "node/sec.code-workspace", "repos": ["node"], "confidential": true}}}
J
FW() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" python3 "$B/scopes" write "$@" 2>&1; }
out=$(FW --from "$WP/pub"); rc=$?
if [ $rc -eq 0 ] && [ -f "$WP/coding.code-workspace" ] && [ ! -e "$WP/node/sec.code-workspace" ]; then
  echo "  ok   write --from outside a confidential scope: the open scope's file written, the confidential one's not"
else echo "  FAIL write --from outside (rc $rc): $out"; fails=$((fails+1)); fi
mkdir -p "$W/scratch/node/s1"   # a folder named after the scope's repo is not in the scope (the guard-scratch trap)
out=$(FW --from "$W/scratch/node/s1"); rc=$?
[ $rc -eq 0 ] && [ ! -e "$WP/node/sec.code-workspace" ] \
  && echo "  ok   …a path that only carries the scope's name is outside it: judged by its own folders, not a slug" \
  || { echo "  FAIL write --from a scope-named scratch folder (rc $rc): $out"; fails=$((fails+1)); }
out=$(FW --from "$WP/node"); rc=$?
if [ $rc -eq 0 ] && [ -f "$WP/node/sec.code-workspace" ] && grep -qx "/sec.code-workspace" "$WP/node/.git/info/exclude" \
   && [ -z "$(git -C "$WP/node" status --porcelain)" ] && printf '%s' "$out" | grep -q "^excluded /sec.code-workspace"; then
  echo "  ok   …from inside it: written, and kept out of its checkout's git by .git/info/exclude"
else echo "  FAIL write --from inside (rc $rc): $out"; fails=$((fails+1)); fi
out=$(FW --from "$WP/node")
if [ "$out" = "✓ 2 scope files current" ] && [ "$(grep -c sec.code-workspace "$WP/node/.git/info/exclude")" = 1 ]; then
  echo "  ok   …a second run: nothing written, the exclude line not repeated"
else echo "  FAIL write --from, second run: $out"; fails=$((fails+1)); fi
echo '!/sec.code-workspace' > "$WP/node/.gitignore"   # a .gitignore that un-ignores it beats the exclude
FW --from "$WP/node" >/dev/null; out=$(FW --from "$WP/node")
if [ "$(grep -c sec.code-workspace "$WP/node/.git/info/exclude")" = 1 ] && printf '%s' "$out" | grep -q "un-ignores it"; then
  echo "  ok   …un-ignored by its .gitignore: the exclude line never repeated, the conflict named"
else echo "  FAIL write --from, un-ignored file: $out"; fails=$((fails+1)); cat "$WP/node/.git/info/exclude"; fi
rm "$WP/node/.gitignore"
bad=0
FW --from "" >/dev/null; [ $? -eq 2 ] || { bad=1; echo '       not refused: write --from ""'; }
for a in "--from" "--from=$WP/pub" "--frm $WP/pub" "--from --dry-run" "--from $WP/pub --from $WP/node"; do
  # shellcheck disable=SC2086
  FW $a >/dev/null; [ $? -eq 2 ] || { bad=1; echo "       not refused: write $a"; }
done
[ $bad -eq 0 ] && echo "  ok   write refuses what it does not understand (--from with no path or an empty one, --from=, a misspelling, twice) → exit 2" \
  || { echo "  FAIL write's options"; fails=$((fails+1)); }
# a run under another's lock waits, then gives up with exit 3 and no ✓ (each run's `only` differs:
# skipping for an open session's run would drop a confidential one's write)
cat > "$W/lockheld.py" <<'PY'
import fcntl, subprocess, sys
with open(sys.argv[1] + "/wharf/scopes-write.lock", "w") as h:
    fcntl.flock(h, fcntl.LOCK_EX)
    r = subprocess.run(sys.argv[2:], capture_output=True, text=True)
    print(r.returncode, r.stdout.strip())
PY
out=$(REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" REGATTA_SCOPES_LOCK_WAIT=1 \
  python3 "$W/lockheld.py" "$W/cfg" python3 "$B/scopes" write --from "$WP/pub")
[ "$out" = "3 " ] && echo "  ok   write --from while another write holds the lock: waits, then exit 3, nothing written, no ✓" \
  || { echo "  FAIL write --from under the lock: [$out]"; fails=$((fails+1)); }

# hooks/sync.py's session-start run: what `write --from` refused is kept in that repo's git dir, and said
# at the next start there, once — never in another repo's session (a confidential refusal stays in its node)
SY="$(cd "$B/../hooks" && pwd)/sync.py"
SR() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" python3 "$SY" --scope-files-run "$1"; }
SN() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" python3 -c \
  'import sys; from pathlib import Path; from importlib.machinery import SourceFileLoader as L; print(L("sy", sys.argv[1]).load_module().scope_files_notes(Path(sys.argv[2])))' "$SY" "$1"; }
SR "$WP/pub"
[ "$(SN "$WP/pub")" = "[]" ] && echo "  ok   sync.py --scope-files-run, all written: nothing to say" \
  || { echo "  FAIL sync.py, clean run: $(SN "$WP/pub")"; fails=$((fails+1)); }
cp "$WP/layer/repos.json" "$W/good.json"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['repos']['stray']={}; json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json"
SR "$WP/node"
out=$(SN "$WP/node")
if printf '%s' "$out" | grep -q "scope workspaces: ✗ stray is in no scope" && [ "$(SN "$WP/node")" = "[]" ]; then
  echo "  ok   …a refused write is said at the next start in that repo, once"
else echo "  FAIL sync.py refused write: $out"; fails=$((fails+1)); fi
[ "$(SN "$WP/pub")" = "[]" ] && echo "  ok   …and never at a start in another repo: a confidential node's refusal stays in it" \
  || { echo "  FAIL sync.py: node's refusal said in pub: $(SN "$WP/pub")"; fails=$((fails+1)); }
printf '{"repos": ' > "$WP/layer/repos.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
printf '%s' "$out" | grep -q "scope workspaces: ✗ bin/scopes write exited" \
  && echo "  ok   …a run that fails with no ✗ line (a torn registry) is recorded as failed, never as clean" \
  || { echo "  FAIL sync.py, torn registry: $out"; fails=$((fails+1)); }
cp "$W/good.json" "$WP/layer/repos.json"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['scopes']['sec']['repos'].append('ghostnode'); json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "a confidential scope this session is outside" && ! printf '%s' "$out" | grep -q -e sec -e ghostnode; then
  echo "  ok   …a fault naming a confidential scope reaches an open repo's record as one line naming none of it"
else echo "  FAIL sync.py: a confidential scope's fault in pub's record: $out"; fails=$((fails+1)); fi
SR "$WP/node"
printf '%s' "$(SN "$WP/node")" | grep -q "ghostnode" && echo "  ok   …and is named in full at a start inside the scope" \
  || { echo "  FAIL sync.py: the fault not named inside sec: $(SN "$WP/node")"; fails=$((fails+1)); }
# a fenced scope whose repos do not read hides none of them: the open repo's record names nothing
# (the second finish review, 2026-11-03: `"repos": "node"` named node as "in no scope")
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['scopes']['sec']['repos']='node'; json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
# the command it names holds this checkout's path, which may hold either word (a worktree named node-*)
if printf '%s' "$out" | grep -q "a malformed confidential scope" && ! printf '%s' "$out" | python3 -c 'import sys; t = sys.stdin.read(); [t := t.replace(a, "") for a in sys.argv[1:]]; print(t)' "$B" "$(cd "$B" && pwd -P)" | grep -q -w -e sec -e node; then
  echo "  ok   …a confidential scope whose repos do not read: one line naming none of it"
else echo "  FAIL sync.py: a malformed confidential scope in pub's record: $out"; fails=$((fails+1)); fi
# a confidential flag that is not plainly true or false is fenced, never read as open
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['scopes']['sec']['confidential']='true'; d['scopes']['sec']['repos'].append('ghostnode'); json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "a confidential scope this session is outside" && ! printf '%s' "$out" | grep -q -e ghostnode -e "scope sec"; then
  echo "  ok   …a confidential flag written \"true\" is fenced: its faults name none of it in an open repo"
else echo "  FAIL sync.py: a \"true\" flag read as open: $out"; fails=$((fails+1)); fi
cp "$W/good.json" "$WP/layer/repos.json"
out=$(REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" REGATTA_SCOPES_LOCK_WAIT=1m python3 "$B/scopes" list 2>&1 >/dev/null; echo "rc=$?")
[ "$out" = "rc=0" ] && echo "  ok   a lock wait that does not read is 60 s, never a crash of every verb" \
  || { echo "  FAIL scopes list under REGATTA_SCOPES_LOCK_WAIT=1m: $out"; fails=$((fails+1)); }
printf '✗ an earlier refusal\n' > "$WP/pub/.git/claude/scope-files"
REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" REGATTA_SCOPES_LOCK_WAIT=1 \
  python3 "$W/lockheld.py" "$W/cfg" python3 "$SY" --scope-files-run "$WP/pub" >/dev/null
[ "$(cat "$WP/pub/.git/claude/scope-files")" = "✗ an earlier refusal" ] \
  && echo "  ok   …a run that never got the lock keeps the record as it was, never an empty one" \
  || { echo "  FAIL sync.py, lock never freed: [$(cat "$WP/pub/.git/claude/scope-files")]"; fails=$((fails+1)); }
git init -q -b main "$WP/quiet"
SP() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$W/missing.json" REGATTA_SCOPE_FILES="$1" python3 -c \
  'import sys; from pathlib import Path; from importlib.machinery import SourceFileLoader as L; L("sy", sys.argv[1]).load_module().spawn_scope_files(Path(sys.argv[2]))' "$SY" "$WP/quiet"; }
# off, and any value it cannot read, never starts the child: a stand-in Popen counts the calls
cat > "$W/spawncount.py" <<'PY'
import sys
from pathlib import Path
from importlib.machinery import SourceFileLoader as L
m = L("sy", sys.argv[1]).load_module()
calls = []
m.subprocess.Popen = lambda *a, **k: calls.append(a)
m.spawn_scope_files(Path(sys.argv[2]))
print(len(calls))
PY
SPN() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$W/missing.json" REGATTA_SCOPE_FILES="$1" python3 "$W/spawncount.py" "$SY" "$WP/quiet"; }
bad=0
for v in off 0 no false bogus; do [ "$(SPN "$v")" = "0" ] || { bad=1; echo "       spawned under REGATTA_SCOPE_FILES=$v"; }; done
[ $bad -eq 0 ] && [ "$(SPN "")" = "1" ] \
  && echo "  ok   REGATTA_SCOPE_FILES=off, or any value but empty or inline, starts no child; empty starts one" \
  || { echo "  FAIL REGATTA_SCOPE_FILES's switch"; fails=$((fails+1)); }
mkdir -p "$W/emptycfg"
[ "$(env -u CLAUDE_REPOS_JSON REGATTA_CONFIG="$W/emptycfg" REGATTA_SCOPE_FILES= python3 "$W/spawncount.py" "$SY" "$WP/quiet")" = "0" ] \
  && echo "  ok   a host with no registry (the public twin's users) starts no child and says nothing" \
  || { echo "  FAIL spawn_scope_files with no registry started a child"; fails=$((fails+1)); }
# sync.py's drive-limits step: the same switch (REGATTA_DRIVE_LIMITS), a stand-in Popen counting the children
cat > "$W/dlcount.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("sy", sys.argv[1]).load_module()
calls = []
m.subprocess.Popen = lambda *a, **k: calls.append(a)
m.spawn_drive_limits()
print(len(calls), " ".join(str(x) for x in (calls[0][0][1:] if calls else [])).replace(sys.argv[2], "<module>"))
PY
DLN() { REGATTA_CONFIG="$W/cfg" REGATTA_DRIVE_LIMITS="$1" python3 "$W/dlcount.py" "$SY" "$(cd "$B/../.." && pwd)"; }
bad=0
for v in off 0 no bogus; do [ "$(DLN "$v")" = "0 " ] || { bad=1; echo "       spawned under REGATTA_DRIVE_LIMITS=$v"; }; done
[ $bad -eq 0 ] && [ "$(DLN "")" = "1 <module>/lighthouse/bin/drive-limits ensure" ] \
  && echo "  ok   sync.py starts drive-limits ensure detached; REGATTA_DRIVE_LIMITS=off (or any value but empty or inline) starts none" \
  || { echo "  FAIL sync.py's drive-limits switch: [$(DLN "")]"; fails=$((fails+1)); }
mkdir -p "$W/dlstate"
printf '⚠ Drive limits: 1 confidential folder(s) not verified\n' > "$W/dlstate/drive-limits.note"
# attended unless a case says otherwise: a dispatched run (this suite's own landing) carries both markers
DLNOTE() { env -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED REGATTA_CONFIG="$W/cfg" PUBLISH_STATE="$W/dlstate" \
  REGATTA_DRIVE_LIMITS="$1" "${@:2}" python3 -c \
  'import sys; from importlib.machinery import SourceFileLoader as L; print("|".join(L("sy", sys.argv[1]).load_module().drive_limits_notes()))' "$SY"; }
[ "$(DLNOTE off)" = "" ] && [ "$(DLNOTE "" REGATTA_UNATTENDED=dispatch)" = "" ] && [ "$(DLNOTE "" CLAUDE_UNATTENDED=1)" = "" ] \
  && [ "$(DLNOTE "")" = "⚠ Drive limits: 1 confidential folder(s) not verified" ] && [ "$(DLNOTE "")" = "" ] \
  && echo "  ok   …its note is said once, at a later attended start; an unattended start leaves it; off says nothing" \
  || { echo "  FAIL sync.py's drive-limits note"; fails=$((fails+1)); }
SP inline
[ -s "$WP/quiet/.git/claude/scope-files" ] && echo "  ok   REGATTA_SCOPE_FILES=inline: run in place (its failure recorded)" \
  || { echo "  FAIL REGATTA_SCOPE_FILES=inline left no record"; fails=$((fails+1)); }

LIVE="${CLAUDE_REPOS_JSON:-${REGATTA_CONFIG:-$HOME/.config/regatta}/wharf/repos.json}"
# the registry's first scope, read back from the file, never named here
SCOPE=$( [ -f "$LIVE" ] && python3 -c "import json,sys; print(next(iter(json.load(open(sys.argv[1])).get('scopes') or {}), ''))" "$LIVE" 2>/dev/null)
if [ -n "$SCOPE" ]; then
  cp "$LIVE" "$F/live.json"
  L() { CLAUDE_REPOS_JSON="$F/live.json" python3 "$B/scopes" "$@" >/dev/null 2>&1; }
  L set "$SCOPE" --open --no-login --no-sheep && cp "$F/live.json" "$F/open.json" \
    && L set "$SCOPE" --confidential --login lab-x \
    && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes'][sys.argv[2]]; sys.exit(0 if s['confidential'] is True and s['login']=='lab-x' else 1)" "$F/live.json" "$SCOPE" \
    && L set "$SCOPE" --open --no-login && cmp -s "$F/live.json" "$F/open.json" \
    && echo "  ok   scopes set <its first scope> --confidential round-trips a copy of this Mac's registry, byte for byte" \
    || { echo "  FAIL scopes set round-trip on a copy of the registry (its first scope)"; fails=$((fails+1)); }
else
  echo "  --   no registry with a scope here: the live round-trip skipped"
fi

# windows on the CLI: write --from deploys a window (a session start does), check names a bad one, and a
# window holding a confidential scope's repo is refused — said without naming the scope to a session outside it
X="$T/win"; XP="$X/projects"; mkdir -p "$X/cfg/regatta"; echo "$XP" > "$X/cfg/regatta/projects"
for d in layer pub node; do git init -q -b main "$XP/$d"; done
mkdir -p "$XP/node/memory"
cat > "$XP/layer/repos.json" <<'J'
{"repos": {"layer": {}, "pub": {}, "node": {}},
 "guarded": ["gone"],
 "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["layer", "pub"]},
            "sec": {"file": "node/sec.code-workspace", "repos": ["node"], "confidential": true}},
 "windows": {"pub/pub.code-workspace": {"folders": ["pub", "layer", "gone"], "settings": {"k": 1}}}}
J
XW() { REGATTA_CONFIG="$X/cfg" CLAUDE_REPOS_JSON="$XP/layer/repos.json" python3 "$B/scopes" "$@" 2>&1; }
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if [f['path'] for f in d['folders']]==['.','../layer'] and d['settings']=={'k':1} else 1)" "$XP/pub/pub.code-workspace" \
   && git -C "$XP/pub" check-ignore -q pub.code-workspace && printf '%s' "$out" | grep -q "gone is not on this Mac — left out of pub/pub.code-workspace"; then
  echo "  ok   write --from: a window written beside its repo, excluded, a folder not cloned here named"
else echo "  FAIL write --from with a window (rc $rc): $out"; fails=$((fails+1)); fi
out=$(XW write --from "$XP/pub")
[ "$out" = "  gone is not on this Mac — left out of pub/pub.code-workspace" ] && echo "  ok   …a second run: nothing written, only the note again" \
  || { echo "  FAIL write --from window, second run: $out"; fails=$((fails+1)); }
out=$(XW check); rc=$?
if [ $rc -eq 0 ] && printf '%s' "$out" | grep -q "1 windows"; then echo "  ok   scopes check: windows counted"
else echo "  FAIL scopes check with a window (rc $rc): $out"; fails=$((fails+1)); fi
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['windows']['pub/pub.code-workspace']['folders'].append('node'); json.dump(d, open(sys.argv[1],'w'))" "$XP/layer/repos.json"
out=$(XW check); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "window pub/pub.code-workspace holds node, a repo of confidential scope sec"; then
  echo "  ok   scopes check: a window holding a confidential scope's repo → exit 1, named"
else echo "  FAIL scopes check on a window holding a confidential repo (rc $rc): $out"; fails=$((fails+1)); fi
out=$(XW write --from "$XP/pub"); rc=$?
# the command it names holds this checkout's path, which may hold either word (a worktree named node-*)
if [ $rc -eq 1 ] && ! printf '%s' "$out" | python3 -c 'import sys; t = sys.stdin.read(); [t := t.replace(a, "") for a in sys.argv[1:]]; print(t)' "$B" "$(cd "$B" && pwd -P)" | grep -q -w -e node -e sec \
   && printf '%s' "$out" | grep -q "a confidential scope this session is outside"; then
  echo "  ok   write --from outside that scope: refused in one line that names none of it"
else echo "  FAIL write --from, window holding a confidential repo (rc $rc): $out"; fails=$((fails+1)); fi
# the landing review's shapes: a path with `..` reaching another checkout, a guarded name below a confidential
# checkout, a guarded name only the config dir lists, and a `guarded` that is not a list of names
WIN() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['windows']=json.loads(sys.argv[2]); d['guarded']=json.loads(sys.argv[3]); json.dump(d, open(sys.argv[1],'w'))" "$XP/layer/repos.json" "$1" "$2"; }
WIN '{"pub/../node/sec.code-workspace": {"folders": ["pub"]}}' '["gone"]'
echo '{"keep": 1}' > "$XP/node/sec.code-workspace"
out=$(XW check); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "is not a plain path under the projects folder" \
   && [ "$(cat "$XP/node/sec.code-workspace")" = '{"keep": 1}' ]; then
  echo "  ok   scopes check: a window path with \`..\` is refused, the file it reaches untouched"
else echo "  FAIL scopes check on a window path with .. (rc $rc): $out"; fails=$((fails+1)); fi
out=$(XW write --from "$XP/pub"); rc=$?
[ $rc -eq 1 ] && [ "$(cat "$XP/node/sec.code-workspace")" = '{"keep": 1}' ] && echo "  ok   …and write --from writes nothing through it" \
  || { echo "  FAIL write --from, window path with .. (rc $rc): $out"; fails=$((fails+1)); }
mkdir -p "$XP/node/drafts"
WIN '{"pub/pub.code-workspace": {"folders": ["pub", "node/drafts"]}}' '["node/drafts"]'
out=$(XW check); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "holds node/drafts, whose folder lies inside or holds confidential scope sec's paths"; then
  echo "  ok   scopes check: a guarded name inside a confidential checkout is refused by its folder"
else echo "  FAIL scopes check on a guarded name inside a confidential checkout (rc $rc): $out"; fails=$((fails+1)); fi
echo "cfgonly" > "$X/cfg/regatta/guarded"
WIN '{"pub/pub.code-workspace": {"folders": ["pub", "cfgonly"]}}' '["gone"]'
out=$(XW check); rc=$?
[ $rc -eq 0 ] && echo "  ok   …a guarded name only the config dir lists is guarded for a window" \
  || { echo "  FAIL scopes check, a window naming a config-dir guarded name (rc $rc): $out"; fails=$((fails+1)); }
# a folder that holds a confidential scope's paths: transcripts (every scope's), a guarded parent of its checkout
mkdir -p "$XP/transcripts/node"
for f in transcripts grp; do
  WIN "{\"pub/pub.code-workspace\": {\"folders\": [\"pub\", \"$f\"]}}" '["gone", "grp"]'
  [ "$f" = grp ] && python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['repos']['grp/sec2']={}; d['scopes']['sec']['repos'].append('grp/sec2'); json.dump(d, open(sys.argv[1],'w'))" "$XP/layer/repos.json" && mkdir -p "$XP/grp" && git init -q -b main "$XP/grp/sec2"
  out=$(XW check); rc=$?
  if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "holds $f, whose folder lies inside or holds confidential scope sec's paths"; then
    echo "  ok   scopes check: a window folder holding a confidential scope's paths ($f) is refused"
  else echo "  FAIL scopes check, a window folder holding confidential paths ($f) (rc $rc): $out"; fails=$((fails+1)); fi
done
rm -f "$X/cfg/regatta/guarded"
WIN '{}' '5'
out=$(XW check); rc=$?
[ $rc -eq 0 ] && ! printf '%s' "$out" | grep -q Traceback && echo "  ok   …a guarded that is not a list, with no window: no crash, as before windows" \
  || { echo "  FAIL scopes check, guarded 5 and no window (rc $rc): $out"; fails=$((fails+1)); }
WIN '{"pub/pub.code-workspace": {"folders": ["pub"]}}' '[{"a": 1}]'
out=$(XW check); rc=$?
[ $rc -eq 1 ] && ! printf '%s' "$out" | grep -q Traceback && printf '%s' "$out" | grep -q "guarded is .*not a list of names" \
  && echo "  ok   …and with a window: one fault, no crash" \
  || { echo "  FAIL scopes check, guarded not names with a window (rc $rc): $out"; fails=$((fails+1)); }

# config freeze (coding-scope S1): scopes set refuses while base .claude/workflow.json sets config_freeze=true;
# an attended caller with --config-freeze-exempt s10-carry is admitted; unattended callers are refused.
CF="$T/cfg-freeze"; mkdir -p "$CF/repo/.claude" "$CF/cfg/regatta" "$CF/cfg/wharf"
printf '{"repos": {"a": {}}, "scopes": {"s": {"file": "s.code-workspace", "repos": ["a"]}}}\n' > "$CF/repo/repos.json"
printf '{"config_freeze": true}\n' > "$CF/repo/.claude/workflow.json"
git -C "$CF/repo" init -q -b main
git -C "$CF/repo" add -A
git -C "$CF/repo" -c user.name=t -c user.email=t@t commit -qm base
git -C "$CF/repo" worktree add -q "$CF/wt" -b claude/test/s10-carry
echo "$CF" > "$CF/cfg/regatta/projects"
SC_ATT() {
  (
    unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS REGATTA_CONFIG_FREEZE_EXEMPT
    REGATTA_CONFIG="$CF/cfg" CLAUDE_REPOS_JSON="$CF/wt/repos.json" python3 "$B/scopes" "$@" 2>&1
  )
}
before_cf=$(cat "$CF/wt/repos.json")
out=$(SC_ATT set s --confidential); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "config freeze is active" && [ "$(cat "$CF/wt/repos.json")" = "$before_cf" ]; then
  echo "  ok   scopes set: refused while base .claude/workflow.json sets config_freeze=true"
else echo "  FAIL scopes set under config freeze (rc $rc): $out"; fails=$((fails+1)); fi

out=$(SC_ATT set s --confidential --config-freeze-exempt wrong); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "unknown exemption" && [ "$(cat "$CF/wt/repos.json")" = "$before_cf" ]; then
  echo "  ok   …unknown --config-freeze-exempt name refused"
else echo "  FAIL scopes set unknown exemption (rc $rc): $out"; fails=$((fails+1)); fi

out=$(CLAUDE_UNATTENDED=dispatch REGATTA_CONFIG="$CF/cfg" CLAUDE_REPOS_JSON="$CF/wt/repos.json" \
      python3 "$B/scopes" set s --confidential --config-freeze-exempt s10-carry 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "attended carry only" && [ "$(cat "$CF/wt/repos.json")" = "$before_cf" ]; then
  echo "  ok   …unattended caller with s10-carry exemption still refused"
else echo "  FAIL scopes set unattended exemption (rc $rc): $out"; fails=$((fails+1)); fi

# Branch editing workflow.json to false cannot disable the base freeze
printf '{"config_freeze": false}\n' > "$CF/wt/.claude/workflow.json"
git -C "$CF/wt" -c user.name=t -c user.email=t@t commit -qam "try unfreeze"
out=$(SC_ATT set s --confidential); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "config freeze is active"; then
  echo "  ok   …branch setting config_freeze=false cannot bypass base freeze"
else echo "  FAIL scopes set tamper check (rc $rc): $out"; fails=$((fails+1)); fi

out=$(SC_ATT set s --confidential --config-freeze-exempt s10-carry); rc=$?
if [ $rc -eq 0 ] && printf '%s' "$out" | grep -q "^wrote " && grep -q '"confidential": true' "$CF/wt/repos.json"; then
  echo "  ok   …attended caller with --config-freeze-exempt s10-carry writes repos.json"
else echo "  FAIL scopes set attended s10-carry (rc $rc): $out"; fails=$((fails+1)); fi

# Fallback when atlas's layer-check is absent: still refuses under config_freeze and admits attended s10-carry
python3 - "$B" "$CF/wt/repos.json" <<'PY' || fails=$((fails+1))
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
from unittest.mock import patch
B, reg = Path(sys.argv[1]), Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("scopes_fb", str(B / "scopes"))
s = importlib.util.module_from_spec(importlib.util.spec_from_loader("scopes_fb", loader))
loader.exec_module(s)
with patch.object(s.common, "tool", return_value=None):
    r1 = s.config_freeze_refusal(reg, environ={})
    r2 = s.config_freeze_refusal(reg, exempt="s10-carry", environ={})
    r3 = s.config_freeze_refusal(reg, exempt="s10-carry", environ={"REGATTA_UNATTENDED": "vendor-build"})
assert r1 and "config freeze is active" in r1, r1
assert r2 is None, r2
assert r3 and "attended carry only" in r3, r3
print("  ok   …fallback without layer-check still refuses, admits attended s10-carry, refuses unattended")

# Read errors are distinct from an active freeze and cannot be exempted.
real_run = s.subprocess.run
for command, rc, body in (("ls-tree", 128, ""), ("show", 128, ""), ("show", 0, "{"),
                          ("show", 0, "[]"), ("show", 0, '{"config_freeze": "on"}')):
    def policy_error(args, **kwargs):
        if args[3] == command:
            return subprocess.CompletedProcess(args, rc, body, "policy read failed")
        return real_run(args, **kwargs)
    with patch.object(s.common, "tool", return_value=None), patch.object(s.subprocess, "run", side_effect=policy_error):
        for exemption, env in ((None, {}), ("s10-carry", {}), (None, {"REGATTA_CONFIG_FREEZE_EXEMPT": "s10-carry"})):
            refused = s.config_freeze_refusal(reg, exempt=exemption, environ=env)
            assert refused and "could not be checked" in refused, (command, rc, body, refused)
print("  ok   …fallback policy read errors and malformed policy refuse even with CLI or env exemptions")

def absent_policy(args, **kwargs):
    if args[3] == "ls-tree":
        return subprocess.CompletedProcess(args, 0, "", "")
    return real_run(args, **kwargs)
with patch.object(s.common, "tool", return_value=None), patch.object(s.subprocess, "run", side_effect=absent_policy):
    assert s.config_freeze_refusal(reg, environ={}) is None
print("  ok   …a successful policy listing proving absence preserves the unfrozen fallback")

# Exercise the guard with the atlas peer present and absent; route the peer in-process so
# discovery failures reach its real main() without depending on the installed Git binary.
import contextlib, io
peer = (B / "../../atlas/bin/layer-check").resolve()
lc = s.common.load_source("scopes_layer_discovery", str(peer))
outcomes = [(128, "", "permission denied"), (128, "", ""), (1, "", ""), (0, "", ""),
            subprocess.TimeoutExpired("git", 30), OSError("discovery unavailable")]
for present in (False, True):
    for outcome in outcomes:
        def discovery_error(args, **kwargs):
            if args[:2] == [sys.executable, str(peer)]:
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = lc.main(args[2:])
                return subprocess.CompletedProcess(args, rc, out.getvalue(), err.getvalue())
            if args[0] == "git" and args[-1] in ("--show-toplevel", "--is-inside-work-tree"):
                if isinstance(outcome, Exception):
                    raise outcome
                rc, out, err = outcome
                if not kwargs.get("text"):
                    out, err = out.encode(), err.encode()
                return subprocess.CompletedProcess(args, rc, out, err)
            return real_run(args, **kwargs)
        with patch.object(s.common, "tool", return_value=peer if present else None), \
                patch.object(s.subprocess, "run", side_effect=discovery_error):
            for exemption in (None, "s10-carry"):
                refused = s.config_freeze_refusal(reg, exempt=exemption, environ={})
                assert refused and "could not be checked" in refused, (present, outcome, exemption, refused)
print("  ok   …discovery failures refuse with or without atlas, including an attended carry exemption")

plain = reg.parent.parent / "non-repository"
(plain / ".claude").mkdir(parents=True)
for frozen in (False, True):
    (plain / ".claude/workflow.json").write_text('{"config_freeze": %s}' % str(frozen).lower())
    with patch.object(s.common, "tool", return_value=None):
        refused = s.config_freeze_refusal(plain / "repos.json", environ={})
    assert bool(refused) == frozen, (frozen, refused)
print("  ok   …confirmed non-repositories retain the local-policy fallback without atlas")

# A registry repo whose trunk is not main answers, with atlas and without (the landing review's finding).
mr = reg.parent.parent / "master-registry"
mr.mkdir()
def g(*a):
    real_run(["git", "-C", str(mr), *a], check=True, capture_output=True, stdin=subprocess.DEVNULL)
g("init", "-q", "-b", "master")
(mr / "repos.json").write_text("[]\n")
g("add", "-A"); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
for present in (False, True):
    with patch.object(s.common, "tool", return_value=peer if present else None):
        assert s.config_freeze_refusal(mr / "repos.json", environ={}) is None, present
(mr / ".claude").mkdir()
(mr / ".claude/workflow.json").write_text('{"main": "master", "config_freeze": true}\n')
g("add", "-A"); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "freeze")
g("checkout", "-qb", "claude/topic")
for present in (False, True):
    with patch.object(s.common, "tool", return_value=peer if present else None):
        refused = s.config_freeze_refusal(mr / "repos.json", environ={})
    assert refused and "config freeze is active" in refused, (present, refused)
mount = ("fatal: not a git repository (or any parent up to mount point /Volumes)\n"
         "Stopping at filesystem boundary (GIT_DISCOVERY_ACROSS_FILESYSTEM not set).\n")
def at_mount(args, **kwargs):
    if args[0] == "git" and args[-1] == "--show-toplevel":
        return subprocess.CompletedProcess(args, 128, "", mount)
    return real_run(args, **kwargs)
(plain / ".claude/workflow.json").write_text('{"config_freeze": false}')
with patch.object(s.common, "tool", return_value=None), patch.object(s.subprocess, "run", side_effect=at_mount):
    assert s.config_freeze_refusal(plain / "repos.json", environ={}) is None
print("  ok   …a master-only registry answers from its trunk or HEAD; git's mount-point form is a non-repository")
(mr / ".claude/workflow.json").write_text('{"main": "claude/topic", "config_freeze": false}\n')
g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "names itself the trunk")
for present in (False, True):
    with patch.object(s.common, "tool", return_value=peer if present else None):
        refused = s.config_freeze_refusal(mr / "repos.json", environ={})
    assert refused and "config freeze is active" in refused, (present, refused)
gl = reg.parent.parent / "gitlink"
(gl / ".claude").mkdir(parents=True)
(gl / ".git").write_text("gitdir: %s\n" % (reg.parent.parent / "no-such-gitdir"))
(gl / ".claude/workflow.json").write_text('{"config_freeze": false}')
for present in (False, True):
    with patch.object(s.common, "tool", return_value=peer if present else None):
        refused = s.config_freeze_refusal(gl / "repos.json", environ={})
    assert refused and "could not be checked" in refused, (present, refused)
print("  ok   …a branch naming itself the trunk still meets the freeze; a dangling gitlink refuses")
PY

# Lifting config_freeze on base restores normal scopes set
printf '{"config_freeze": false}\n' > "$CF/repo/.claude/workflow.json"
git -C "$CF/repo" -c user.name=t -c user.email=t@t commit -qam "lift freeze"
out=$(SC_ATT set s --open); rc=$?
if [ $rc -eq 0 ] && printf '%s' "$out" | grep -q "^wrote "; then
  echo "  ok   …once base lifts config_freeze, scopes set succeeds without exemption"
else echo "  FAIL scopes set after freeze lifted (rc $rc): $out"; fails=$((fails+1)); fi

# this Mac's registry (the core's repos_json(), C3): every repo in exactly one scope — skipped
# where there is none, as on a CI runner
if [ -z "${CLAUDE_REPOS_JSON:-}" ] && [ ! -e "${REGATTA_CONFIG:-$HOME/.config/regatta}/wharf/repos.json" ] \
   && [ ! -L "${REGATTA_CONFIG:-$HOME/.config/regatta}/wharf/repos.json" ]; then   # a dangling link fails below
  echo "  --   no registry here: the live scopes check skipped"
else
  out=$(python3 "$B/scopes" check 2>&1)
  if [ $? -eq 0 ]; then echo "  ok   $out"; else echo "  FAIL bin/scopes check on this Mac's registry:"; echo "$out" | sed 's/^/       /'; fails=$((fails+1)); fi
fi

[ $fails -eq 0 ] && echo "test_scopes: all ok" || { echo "test_scopes: $fails failing"; exit 1; }
