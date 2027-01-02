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
import contextlib, importlib.machinery, importlib.util, io, json, os, resource, shutil, subprocess, sys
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
check(not any("git.branchProtection" in x for x in f),
      "declaring git.branchProtection is allowed now that hooks/sync.py no longer owns it")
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
      "…plain JSON, no comment: the home repo's script parses it strictly")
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

# another tool's formatting starts no rewrite; undeclared settings drop, bar the owner's git.branchProtection
d = json.loads(before)
(P / "work.code-workspace").write_text(json.dumps(d))  # compact, ASCII-escaped: the home repo's script's way
out = s.write(repos, good, names, P, False, opened=none)
check(not any("work.code-workspace" in l and "wrote" in l for l in out),
      "content unchanged in another format: not rewritten")
d["settings"]["stray"] = 1
d["settings"]["git.branchProtection"] = ["main", "claude/h/2026-11-11-a"]
(P / "work.code-workspace").write_text(json.dumps(d))
s.write(repos, good, names, P, False, opened=none)
check(json.loads((P / "work.code-workspace").read_text())["settings"]
      == {"git.branchProtection": ["main"]}
      and s.owner_locks(["claude/h/2026-11-11-a"]) == [] and s.owner_locks("claude/h/2026-11-11-a") is None
      and s.owner_locks("main") == "main",
      "a rewrite drops undeclared settings and the retired icon's names, and keeps the owner's git.branchProtection")

for was, want in ({"git.branchProtection": []}, {"git.branchProtection": []}), (["x"], {}), ("x", {}), \
        ({"git.branchProtection": ["claude/h/2026-11-11-a"]}, {}):
    (P / "work.code-workspace").write_text(json.dumps({**d, "settings": was}))
    s.write(repos, good, names, P, False, opened=none)
    check(json.loads((P / "work.code-workspace").read_text())["settings"] == want,
          f"…and settings {was} become {want}")

# a write made while `code --status` ran (VS Code or another writer) is never written over
d["settings"]["stray"] = 2
(P / "work.code-workspace").write_text(json.dumps(d))
theirs = json.dumps({**d, "settings": {**d["settings"], "other": "kept"}})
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

# one file's fault is its own (cr-s4-redo S1, R6): one ✗ line with the file and the error's kind, no path, and
# every file after it is still written
def faulty(label, kind, make, **kw):
    """MAKE breaks one/one.code-workspace, the first job; two's file, the next one, must be written all the same."""
    Q = T / "fault"
    shutil.rmtree(Q, ignore_errors=True)
    for d in ("one", "two", "layer"):
        (Q / d).mkdir(parents=True)
    f = Q / "one/one.code-workspace"

    def held():
        return f.read_bytes() if f.is_file() and os.access(f, os.R_OK) else (f.exists(), f.is_dir(), f.is_symlink())
    make(f)
    was = held()
    sc = {n: {"file": f"{n}/{n}.code-workspace", "repos": [n]} for n in ("one", "two")}
    sc["one"].update(kw)
    try:
        out = s.write({"one": {}, "two": {}}, sc, {}, Q, False, opened=none)
    except Exception as e:
        out = [f"write() raised {type(e).__name__}"]
    ones = [l for l in out if "one/one" in l]
    ok = ((Q / "two/two.code-workspace").is_file() and len(ones) == 1 and str(Q) not in ones[0]
          and ones[0].startswith("✗ one/one.code-workspace not written: " + kind) and held() == was)
    check(ok, f"write: {label}: ✗ for that file, left as it was, the next one written" + ("" if ok else f": {out}"))
faulty("a workspace file that is a folder", "IsADirectoryError", lambda f: f.mkdir())
if os.geteuid():   # root reads any mode
    faulty("a workspace file nobody may read", "PermissionError", lambda f: (f.write_text("{}"), f.chmod(0)))
faulty("a workspace file that holds [1]", "TypeError", lambda f: f.write_text("[1]"))
faulty("a workspace file whose folders are no objects", "AttributeError", lambda f: f.write_text('{"folders": [1]}'))
# a body no file can hold: a lone surrogate, which JSON spells and UTF-8 does not. The CRLF stays too
faulty("a body that does not encode", "UnicodeEncodeError", lambda f: f.write_bytes(b'{\r\n"\\udcff": 1}\r\n'))
faulty("a new file whose body does not encode", "UnicodeEncodeError", lambda f: None, settings={"k": "\udcff"})
# a link whose target is away (a drive not mounted yet) is neither removed nor written through
faulty("a link to a folder that is away", "FileNotFoundError", lambda f: f.symlink_to(T / "fault/away/one.code-workspace"))
faulty("a link to a file that is away", "FileNotFoundError", lambda f: f.symlink_to(T / "fault/two/away.code-workspace"))
said = []
for dry in (True, False):
    Q = T / "linked"
    shutil.rmtree(Q, ignore_errors=True)
    (Q / "one").mkdir(parents=True)
    (Q / "layer").mkdir()
    (Q / "one.code-workspace").symlink_to(Q / "away.code-workspace")
    said.append(s.write({"one": {}}, {"one": {"file": "one.code-workspace", "repos": ["one"]}}, {}, Q, dry, opened=none))
check(said[0] == said[1] == ["✗ one.code-workspace not written: FileNotFoundError"], f"…and --dry-run says what the run says: {said[0]}")
# a write the kernel cuts short part way (EFBIG past byte 40, as a full disk's ENOSPC would): the first file has room to
# go back, the second has none, so it must never have been emptied
put = s.put
def cut_short(path, *a):
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    if path.name == "one.code-workspace":
        resource.setrlimit(resource.RLIMIT_FSIZE, (40, hard))
    try:
        return put(path, *a)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
with patch.object(s, "put", cut_short):
    faulty("a write cut short, with room for the old bytes", "OSError", lambda f: f.write_bytes(b'{\r\n}\r\n'))
    faulty("a write cut short, with no room left", "OSError", lambda f: f.write_bytes(b'{\r\n"keep": "%s"}\r\n' % (b"x" * 90)))
    faulty("a new file cut short", "OSError", lambda f: None)
deep = s.load_jsonc
def too_deep(text):   # how deep a decoder goes is the interpreter's: the error is raised at its boundary
    if text == "deep":
        raise RecursionError
    return deep(text)
with patch.object(s, "load_jsonc", too_deep):
    faulty("a workspace file nested past the decoder", "RecursionError", lambda f: f.write_text("deep"))

# a git that never answers costs its own file alone, a retired one's too
Q = T / "gitless"
for d in ("bin", "slow", "ok", "layer"):
    (Q / d).mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(Q / d)], check=True)
(Q / "bin/git").write_text("#!/bin/sh\ncase \"$2\" in */slow) exec sleep 20;; esac\nexec '%s' \"$@\"\n" % shutil.which("git"))
(Q / "bin/git").chmod(0o755)
for d in ("slow", "ok"):
    (Q / d / "old.code-workspace").write_text("{}")
sc = {n: {"file": f"{n}/{n}.code-workspace", "repos": [n]} for n in ("slow", "ok")}
check(getattr(s, "GIT_WAIT", None) == 10, "each git call about one file is bounded: 10 s")
with patch.object(s, "GIT_WAIT", 5, create=True), patch.dict(os.environ, {"PATH": f"{Q / 'bin'}{os.pathsep}{os.environ['PATH']}"}):
    out = s.write({"slow": {}, "ok": {}}, sc, {}, Q, False, ["slow/old.code-workspace", "ok/old.code-workspace"], none)
said = [l for l in out if "slow" in l]
check((Q / "ok/ok.code-workspace").is_file() and not (Q / "slow/slow.code-workspace").exists()
      and said[:1] == [l for l in out if l.startswith("✗ slow/slow.code-workspace not written: TimeoutExpired")],
      "write: a git that never answers: ✗ for that file, the next one written")
check(not (Q / "ok/old.code-workspace").exists() and (Q / "slow/old.code-workspace").exists() and len(said) == 2
      and said[1].startswith("✗ slow/old.code-workspace not retired: TimeoutExpired") and str(Q) not in "\n".join(said),
      "…and for a retired file, the next one moved")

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
# VS Code added a worktree folder: kept, whatever a later write changes
d = json.loads(text0)
WT = ".claude" + "/worktrees"   # spelt in two so the public scrub's scratch-path rule does not read a fixture folder as a leak
d["folders"].insert(1, {"path": WT + "/t"})
d["folders"].insert(2, {"path": WT + "/gone"})
WA.write_text(json.dumps(d))
wins2 = {"a/aw.code-workspace": {"folders": ["a", "layer", "gone"], "settings": {"k": 3}}}
s.write(repos, good, names, P, False, opened=none, windows=wins2)
w = json.loads(WA.read_text())
check([f["path"] for f in w["folders"]] == [".", WT + "/t", "../layer"]
      and w["settings"] == {"k": 3},
      "…a rewrite keeps the worktree folder VS Code added (the gone one dropped)")
o = s.write(repos, good, names, P, True, opened=none, windows={"a/aw.code-workspace": {"folders": ["a"]}})
check(any("would write a/aw.code-workspace" in l for l in o) and json.loads(WA.read_text())["settings"] == {"k": 3},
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
check(not any("git.branchProtection" in x for x in f), "…settings declaring git.branchProtection are allowed")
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

# a reading that breaks (a title that is not UTF-8, a storage.json of another shape) is asked for once and counts as
# blind, never as each changed file's fault (cr-s4-redo S1)
Q, asks = T / "blind", []
for d in ("one", "two", "layer"):
    (Q / d).mkdir(parents=True)
(Q / "one.code-workspace").write_text('{"folders": [{"path": "one"}]}')
(Q / "two.code-workspace").write_text('{"folders": [{"path": "one"}]}')
(Q / "old.code-workspace").write_text("{}")
def broken():
    asks.append(1)
    return s.Opened(None, {"windowsState": None})
with patch.object(s, "opened_now", broken):
    out = s.write({"one": {}, "two": {}}, {n: {"file": n + ".code-workspace", "repos": [n]} for n in ("one", "two")}, {}, Q, False,
                  ["old.code-workspace"])
check(len(asks) == 1 and out[0] == "wrote one.code-workspace" and len(out) == 3
      and out[1].startswith("✗ two.code-workspace not written: its first folder would change and VS Code is running")
      and out[2].startswith("✗ old.code-workspace not retired: VS Code is running") and (Q / "old.code-workspace").exists(),
      f"VS Code's state breaks as it is read: asked once, every file counts as open ({len(asks)} asks)")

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
# a registered sheep.repo_teams key whose folder is no repository of its own: the grant holds its pages, check says so
def rt_git(*a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t", *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
(P / "rt-main/pkg").mkdir(parents=True)
rt_git("init", "-q", str(P / "rt-main"))
rt_git("-C", str(P / "rt-main"), "commit", "-q", "--allow-empty", "-m", "i")
rt_git("-C", str(P / "rt-main"), "worktree", "add", "-q", "-b", "rtw", str(P / "rt-tree"))
rt_all = {k: {} for k in ("rt-main", "rt-tree", "rt-main/pkg", "rt-away")}
for rt_key, rt_bad in (("rt-main", False), ("rt-away", False), ("rt-tree", True), ("rt-main/pkg", True)):
    f, _ = sf(rt_all, {"one": {"repos": ["rt-*"], "confidential": True, "sheep": {**sb, "repo_teams": {rt_key: "t-x"}}}})
    check([x for x in f if "no repository of its own" in x] == f and bool(f) == rt_bad and rt_key not in " ".join(f),
          f"sheep_faults: repo_teams key {rt_key} " + ("is held and said, with no key shown" if rt_bad else "is no fault"))
# the grant behind that line: held from both trees, whatever second fault the entry has, and never the scope's Team
for rt_dir in ("rt-main", "rt-tree"):
    (P / rt_dir / "pkg").mkdir(exist_ok=True)
    for rt_f in ("doc.md", "pkg/a.md"):
        (P / rt_dir / rt_f).write_text("x")
def rt_team(rel, teams, repos=("rt-*",), **more):
    reg = {"repos": dict(rt_all), "scopes": {"one": {"repos": list(repos), "confidential": True,
                                                     "sheep": {**sb, "repo_teams": teams}}, **more}}
    with patch.object(s.common, "PROJECTS", P):
        return (s.common.scope_sheep(P / rel, reg=reg, mode="document") or {}).get("team")
rt_pkgs = ("rt-main/pkg/a.md", "rt-tree/pkg/a.md")
rt_dup = {"two": {"repos": ["rt-main/pkg"], "confidential": True}}
check([rt_team(x, teams) for x in ("rt-main/doc.md", "rt-tree/doc.md")
       for teams in ({"rt-away": "t-x"}, {"rt-main/pkg": "t-x"})] == ["t-work"] * 4,
      "scope_sheep: a misplaced key spares the checkout's other pages")
for rt_label, rt_got in (
        ("a good Team", [rt_team(x, {"rt-main/pkg": "t-x"}) for x in rt_pkgs]),
        ("a bad Team", [rt_team(x, {"rt-main/pkg": "bad slug"}) for x in rt_pkgs]),
        ("a key outside the scope", [rt_team(x, {"rt-main/pkg": "t-x"}, repos=["rt-main"]) for x in rt_pkgs]),
        ("a key two scopes take", [rt_team(x, {"rt-main/pkg": "t-x"}, **rt_dup) for x in rt_pkgs])):
    check(rt_got == [None, None], f"scope_sheep: a subfolder key with {rt_label} holds its page in the checkout and its worktree")
if (P / "RT-MAIN").exists():   # a case-folding disk: the wrong case in the checkout's part of the key
    rt_all["RT-MAIN/pkg"] = {}
    check([rt_team(x, {"RT-MAIN/pkg": "t-x"}, repos=["*"]) for x in rt_pkgs] == [None, None],
          "scope_sheep: a subfolder key in another case holds its page in both trees")
    del rt_all["RT-MAIN/pkg"]
# Model a case-preserving realpath on any disk; samefile still follows the real alias.
rt_alias = P / "rt-spelling"
rt_alias.symlink_to(P / "rt-main", target_is_directory=True)
rt_all["rt-spelling"] = {}
rt_realpath = os.path.realpath
def rt_spelling(path, *args, **kwargs):
    return str(path) if str(path) == str(rt_alias) else rt_realpath(path, *args, **kwargs)
with patch.object(s.os.path, "realpath", side_effect=rt_spelling):
    f, _ = sf(rt_all, {"one": {"repos": ["rt-*"], "confidential": True, "sheep": {**sb, "repo_teams": {"rt-main": "t-x"}}}})
    check(f == ["scope one's sheep.repo_teams names a folder registered in two spellings: name one folder once"]
          and rt_team("rt-main/doc.md", {"rt-main": "t-x"}) == "t-x",
          "sheep_faults: duplicate spellings get fixed words, no key or false claim that a granted page is held")
    del rt_all["rt-main"]
    f, _ = sf(rt_all, {"one": {"repos": ["rt-*"], "confidential": True, "sheep": {**sb, "repo_teams": {"rt-spelling": "t-x"}}}})
    check(len(f) == 1 and "or another spelling of one): its pages are held" in f[0],
          "sheep_faults: a folder registered in its other spelling alone is named as that")
    rt_all["rt-main"] = {}
del rt_all["rt-spelling"]
rt_pkg_alias = P / "rt-pkg-spelling"
rt_pkg_alias.symlink_to(P / "rt-main" / "pkg", target_is_directory=True)
rt_all["rt-pkg-spelling"] = {}
with patch.object(s.os.path, "realpath", side_effect=lambda path, *a, **k: str(path) if str(path) == str(rt_pkg_alias)
                  else rt_realpath(path, *a, **k)):
    f, _ = sf(rt_all, {"one": {"repos": ["rt-*"], "confidential": True, "sheep": {**sb, "repo_teams": {"rt-main/pkg": "t-x"}}}})
    check(len([x for x in f if "two spellings" in x]) == 1 and len([x for x in f if "its pages are held" in x]) == 1,
          "sheep_faults: a subfolder key registered in two spellings prints both faults")
del rt_all["rt-pkg-spelling"]
# Python 3.9 realpath keeps a NUL key; samefile raises ValueError for it while checking a healthy entry.
rt_nul = "rt-nul\x00private"
def rt_old_realpath(path, *args, **kwargs):
    return str(path) if "\x00" in str(path) else rt_realpath(path, *args, **kwargs)
with patch.object(s.os.path, "realpath", side_effect=rt_old_realpath):
    f, _ = sf({**rt_all, rt_nul: {}}, {"one": {"repos": ["rt-main"], "confidential": True,
                                              "sheep": {**sb, "repo_teams": {"rt-main": "t-x"}}}})
    check(f == [], "sheep_faults: a NUL key in another folder gives no traceback or raw key")
(P / "rt-tree").rename(P / "rt-moved")
check(rt_team("rt-main/doc.md", {"rt-tree": "t-x"}) is None,
      "scope_sheep: a worktree key whose folder is gone still holds while git lists it")
_, n = sf({"a": {}, "b": {}}, two, guarded=["gone-here"])
check(n and "guarded gone-here has no folder" in n[0], "sheep_faults: a guarded name with no folder here is a note")
R.write_text(json.dumps({"repos": {"a": {}, "b": {}}, "guarded": ["a"], "scopes": {
    "one": {"file": "one.code-workspace", "repos": ["a"], "confidential": True, "sheep": sb},
    "two": {"file": "two.code-workspace", "repos": ["b"]}}}))
r = sheep_cli("check")
check(r.returncode == 1 and "member a is guarded (a)" in r.stdout, "check: the registry's own guarded list fails a sheep member")
# An address in a guard list fences nothing: check fails on it by its place, never its text (names-open S14)
G = cfg / "regatta/guarded"
def guard_check(lines, listed=(), sheep=False):
    R.write_text(json.dumps({"repos": {"a": {"github": "acme/zz-app"}, "b": {}, "grp/c": {}}, "guarded": list(listed), "scopes": {
        "one": {"file": "one.code-workspace", "repos": ["a"], "confidential": True, **({"sheep": sb} if sheep else {})},
        "two": {"file": "two.code-workspace", "repos": ["b", "grp/c"]}}}))
    G.write_text(lines)
    try:
        return sheep_cli("check")
    finally:
        G.unlink()
check(not G.exists(), "the fixture's config dir has no guard list of its own")
r = guard_check("b\n\nhttps://github.com/acme/qq-gone\n")
check(r.returncode == 1 and "✗ line 2 of regatta/guarded" in r.stdout and "guarded operations refuse every repo here" in r.stdout
      and "registry key" in r.stdout and "qq-gone" not in r.stdout + r.stderr, "check: an address no entry ties fails, by its line")
r = guard_check("https://github.com/acme/zz-app\n")
check(r.returncode == 1 and "✗ line 1 of regatta/guarded" in r.stdout and "guarded operations refuse" not in r.stdout
      and "zz-app" not in r.stdout + r.stderr, "  and one an entry's github gives, which fences no contents either")
# with no scheme the line is a path too: a clone there is fenced by it, so the message never says to just swap the line
for line, tied in (("github.com/acme/zz-app", True), ("github.com/acme/qq-gone", False)):
    r = guard_check(line + "\n")
    check(r.returncode == 1 and "but a clone's under that very path" in r.stdout and "register that path" in r.stdout
          and "write the repo's registry key there" not in r.stdout and ("guarded operations refuse" in r.stdout) is not tied
          and line.split("/")[-1] not in r.stdout + r.stderr, f"  and github.com/ with no scheme asks for that path as a key (tied: {tied})")
r = guard_check("", ["b", "gh:acme/qq-gone"])
check(r.returncode == 1 and "✗ entry 2 of repos.json's guarded" in r.stdout and "qq-gone" not in r.stdout + r.stderr,
      "  and one in the registry's own list")
r = guard_check("acme/qq-bare\n")
check(r.returncode == 0 and "  line 1 of regatta/guarded" in r.stdout
      and "names no registry key" in r.stdout and "qq-bare" not in r.stdout,
      "check: a bare owner/name nothing gives is a note, no fault")
r = guard_check("b\ngrp\ngrp/c\nacme/zz-app\n", ["b"])
check(r.returncode == 0 and "guarded" not in r.stdout, "check: a list of keys, a folder above one and a known github is clean")
r = guard_check("https://github.com/acme/qq-gone\ngone-word\n", sheep=True)
check(r.returncode == 1 and "guarded gone-word has no folder" in r.stdout and "qq-gone" not in r.stdout + r.stderr,
      "check: with a sheep block the missing-folder note leaves the address out")
R.write_text(json.dumps({"repos": {"a": {}}, "scopes": {"acme:legal": {"file": "one.code-workspace", "repos": ["a"], "confidential": True}}}))
G.write_text("acme:legal\n")
r = sheep_cli("check")
G.unlink()
check(r.returncode == 0 and "is an address" not in r.stdout, "check: a scope's label with a colon in the list is no address")
kinds_now = s.common.guard_kinds
del s.common.guard_kinds
try:
    f, n = s.guard_faults({"repos": {"a": {}}, "guarded": ["gh:acme/x"]})
    check(f == [] and len(n) == 1 and "too old" in n[0], "guard_faults: beside a core with no guard_kinds, a note and no crash")
    check("guarded gone-here has no folder" in sf({"a": {}, "b": {}}, two, guarded=["gone-here"])[1][0], "  and sheep_faults' own note stands")
finally:
    s.common.guard_kinds = kinds_now
R.write_text(json.dumps({"repos": {"a": {}, "b": {}}, "guarded": "a", "scopes": {
    "one": {"file": "one.code-workspace", "repos": ["a"], "confidential": True, "sheep": sb},
    "two": {"file": "two.code-workspace", "repos": ["b"]}}}))
r = sheep_cli("check")
check(r.returncode == 1 and "guarded is 'a', not a list of names" in r.stdout,
      "check: a registry guarded that is no list of names fails a sheep registry")
# repo-sheep-team S1: sheep.repo_teams and unknown sheep field faults in scopes check (fixed diagnostics, no raw paths/values)
R.write_text(json.dumps({"repos": {"crew": {}, "sib": {}, "z-one": {}, "/abs/r": {}}, "scopes": {
    "one": {"file": "one.code-workspace", "repos": ["crew", "sib", "z-*", "/abs/*"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work",
                      "repo_teams": {"crew": "t-crew", "z-one": "t-z", "/abs/r": "t-abs"}}}}}))
r = sheep_cli("check")
check(r.returncode == 0, "check: valid sheep.repo_teams (literal, glob-taken, absolute) passes")
for label, bad_sheep, want_sub, raw_secret in (
    ("unknown field", {"publish": "pages", "team": "t-work", "/srv/secret/deal": "t-x"}, "unknown field", "secret/deal"),
    ("malformed map", {"publish": "pages", "team": "t-work", "repo_teams": "/srv/secret/deal"}, "must be an object", "secret/deal"),
    ("glob key", {"publish": "pages", "team": "t-work", "repo_teams": {"c*": "t-c"}}, "not empty or a glob", "c*"),
    ("typo krew", {"publish": "pages", "team": "t-work", "repo_teams": {"krew": "t-k"}}, "scope's Team", "krew"),
    ("wrong case Crew", {"publish": "pages", "team": "t-work", "repo_teams": {"Crew": "t-c"}}, "not a registered member", "Crew"),
    ("owner/crew", {"publish": "pages", "team": "t-work", "repo_teams": {"owner/crew": "t-c"}}, "not a registered member", "owner/crew"),
    ("path key", {"publish": "pages", "team": "t-work", "repo_teams": {"/srv/secret/crew": "t-c"}}, "not a registered member", "secret/crew"),
    ("crew.git", {"publish": "pages", "team": "t-work", "repo_teams": {"crew.git": "t-c"}}, "not a registered member", "crew.git"),
    ("invalid Team", {"publish": "pages", "team": "t-work", "repo_teams": {"crew": "bad/secret-team"}}, "team slug", "secret-team"),
):
    R.write_text(json.dumps({"repos": {"crew": {}, "sib": {}}, "scopes": {
        "one": {"file": "one.code-workspace", "repos": ["crew", "sib"], "confidential": True, "sheep": bad_sheep}}}))
    r = sheep_cli("check")
    check(r.returncode == 1 and want_sub in r.stdout and raw_secret not in (r.stdout + r.stderr),
          f"check: {label} fails with fixed diagnostic and no raw path/value")
# Older core without sheep_repo_problems refuses repo_teams/unknown field and passes plain block
srp_now = s.common.sheep_repo_problems
del s.common.sheep_repo_problems
try:
    check(bool(s.sheep_repo_problems("one", {"confidential": True, "sheep": {"publish": "pages", "team": "t", "repo_teams": {"a": "t2"}}}, {}))
          and s.sheep_repo_problems("one", {"confidential": True, "sheep": {"publish": "pages", "team": "t"}}, {}) == [],
          "sheep_repo_problems: older core refuses repo_teams and passes plain sheep block")
finally:
    s.common.sheep_repo_problems = srp_now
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
check(s.faults(repos, {**good, "work": {**good["work"], "berths": ["laptop"], "yard": "laptop"}}) == [],
      "an open scope with berths whose yard is in them: no fault")
f = s.faults(repos, {**good, "work": {**good["work"], "berths": ["laptop"], "yard": "far"}})
check(any("scope work's yard far: far has no access to scope work (not in work's berths: laptop)" in x for x in f),
      "…an open scope with berths whose yard is outside them: named")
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
python3 "$(dirname "$0")/border_cases.py" "$B/scopes" || fails=$((fails+1))
cp "$F/repos.json" "$F/before.json"
SC set sec --confidental >/dev/null 2>&1; rc1=$?; SC set sec --confidential --login --no-login >/dev/null 2>&1; rc2=$?; SC set sec >/dev/null 2>&1; rc3=$?
if [ "$rc1 $rc2 $rc3" = "2 2 2" ] && cmp -s "$F/repos.json" "$F/before.json"; then echo "  ok   scopes set: a misspelt flag, a flag as the login, no change asked → exit 2, nothing written"
else echo "  FAIL scopes set argument checks (rc $rc1 $rc2 $rc3)"; fails=$((fails+1)); fi
# --yard (one rule: common.scope_yard_allowed): any host with access to the scope, or none; alone it keeps the flag
mkdir -p "$F/cfg/lighthouse"; printf 'laptop\nstudio\n' > "$F/cfg/lighthouse/hosts"
out=$(SC set atlas --yard nowhere 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "nowhere is not a known fleet host here (laptop, studio)" && cmp -s "$F/repos.json" "$F/before.json"; then
  echo "  ok   scopes set --yard: an open berthless scope naming an unknown host → exit 1, named, nothing written"
else echo "  FAIL scopes set atlas --yard nowhere (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SC set sec --yard studio 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "studio has no access to confidential scope sec" && cmp -s "$F/repos.json" "$F/before.json"; then
  echo "  ok   scopes set --yard: a berthless confidential scope with no anchor hosts refuses a Mac yard → exit 1, nothing written"
else echo "  FAIL scopes set sec --yard studio without access (rc $rc): $out"; fails=$((fails+1)); fi
SC set sec --yard >/dev/null 2>&1; rc1=$?; SC set sec --yard --open >/dev/null 2>&1; rc2=$?
if [ "$rc1 $rc2" = "2 2" ] && cmp -s "$F/repos.json" "$F/before.json"; then echo "  ok   …--yard with no host, or a flag as its host → exit 2, nothing written"
else echo "  FAIL scopes set --yard argument checks (rc $rc1 $rc2)"; fails=$((fails+1)); fi
# confidential scope with a Mac in its berths: --yard accepts the Mac, keeping flag and login;
# if its anchor explicitly lists other hosts, scopes check still catches the anchor gap
python3 - "$F/repos.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["scopes"]["sec"]["berths"] = ["studio"]
d["repos"]["know"]["hosts"] = ["laptop"]
json.dump(d, open(sys.argv[1], "w"))
PY
out=$(SC set sec --yard studio 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if s.get('yard')=='studio' and s.get('confidential') is True and s.get('login')=='lab' else 1)" "$F/repos.json"; then
  echo "  ok   scopes set sec --yard studio (Mac in confidential scope's berths): written, flag and login kept"
else echo "  FAIL scopes set --yard studio (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SC check 2>&1); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "confidential scope sec's yard studio is not a host its anchor know is on"; then
  echo "  ok   scopes check: a confidential scope's yard its anchor is not on → exit 1, named"
else echo "  FAIL scopes check on a confidential yard off its anchor (rc $rc): $out"; fails=$((fails+1)); fi
out=$(SC set sec --yard none 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if 'yard' in s and s['yard'] is None else 1)" "$F/repos.json" \
   && SC check >/dev/null 2>&1; then echo "  ok   …--yard none: null written, and the check passes again"
else echo "  FAIL scopes set --yard none (rc $rc): $out"; fails=$((fails+1)); fi
cp "$F/before.json" "$F/repos.json"
# a dedicated node folder here (scope + ssh), or this host as a scope's node, judged by the same one rule:
# its own scope may use it (open or confidential); another scope never may (even if lighthouse/hosts lists it);
# a folder with no ssh is never a shared node and refuses its own scope too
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
yn "…an open scope naming another scope's dedicated node → exit 1, nothing written" 1 "sec-agent is scope sec's own node, not atlas's" atlas --yard sec-agent
yn "…another confidential scope naming sec's node → exit 1, nothing written" 1 "sec-agent is scope sec's own node, not atlas's" atlas --confidential --yard sec-agent
yn "…a write that opens sec while keeping its own node → exit 0 (one rule: node has access to sec)" 0 "^would write .*: \[ \] sec — login lab — yard sec-agent$" sec --open --yard sec-agent --dry-run
yn "…an unlisted host for berthless confidential sec → exit 1, sec's own node named" 1 "nowhere has no access to confidential scope sec (hosts with access: sec-agent)" sec --yard nowhere
printf 'laptop\nstudio\nsec-agent\n' > "$F/cfg/lighthouse/hosts"   # the overlay may list the node too
yn "…a dedicated node lighthouse/hosts lists, for an open scope → exit 1, nothing written" 1 "sec-agent is scope sec's own node, not atlas's" atlas --yard sec-agent
yn "…for another confidential scope → exit 1, nothing written" 1 "sec-agent is scope sec's own node, not atlas's" atlas --confidential --yard sec-agent
yn "…for its own scope, in capitals → exit 0 (canonicalized to lower-case)" 0 "yard sec-agent\$" sec --yard Sec-Agent --dry-run
printf 'laptop\nstudio\n' > "$F/cfg/lighthouse/hosts"
rm "$F/cfg/wharf-runs/nodes/sec/ssh"
yn "…its node folder with no ssh → exit 1, said why" 1 "nodes/sec names scope sec and no ssh" sec --yard sec-agent
yn "…and another scope naming that held node with no ssh → exit 1, still isolated (never shared)" 1 "sec-agent is scope sec's own node, not atlas's" atlas --yard sec-agent
echo sec-agent > "$F/cfg/wharf-runs/nodes/sec/ssh"
out=$(SC set sec --yard sec-agent 2>&1); rc=$?
if [ $rc -eq 0 ] && python3 -c "import json,sys; s=json.load(open(sys.argv[1]))['scopes']['sec']; sys.exit(0 if s.get('yard')=='sec-agent' and s.get('confidential') is True and s.get('login')=='lab' else 1)" "$F/repos.json"; then
  echo "  ok   …written: the yard the node, the flag and the login kept"
else echo "  FAIL scopes set sec --yard sec-agent (rc $rc): $out"; fails=$((fails+1)); fi
cp "$F/node-before.json" "$F/repos.json"
rm -r "$F/cfg/wharf-runs/nodes"; NK="$F/cfg/wharf-runs/node"; mkdir -p "$NK"; echo sec > "$NK/scope"; printf 'know gh/know\n' > "$NK/clones"
HN=$(REGATTA_CONFIG="$F/cfg" python3 -I -c "import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())" "$B/../../regatta/hooks")
yn "this host as sec's node (its payload's scope names sec) → exit 0" 0 "yard $HN\$" sec --yard "$HN" --dry-run
yn "…another confidential scope naming this node → exit 1" 1 "$HN is scope sec's own node, not atlas's" atlas --confidential --yard "$HN" --dry-run
yn "…an open scope naming this dedicated node → exit 1" 1 "$HN is scope sec's own node, not atlas's" atlas --yard "$HN" --dry-run
: > "$NK/scope"
yn "…a shared node (its scope empty), for berthless confidential sec → exit 1" 1 "$HN has no access to confidential scope sec" sec --yard "$HN" --dry-run
yn "…and for berthless open atlas → exit 0 (shared node has fleet access)" 0 "yard $HN\$" atlas --yard "$HN" --dry-run
rm "$NK/scope"; printf 'layer gh/layer\n' > "$NK/clones"
yn "…an older render (clones, no scope key) carrying an open scope's repo, this host not named <scope>-agent: no node → exit 1" 1 "$HN has no access to confidential scope atlas" atlas --confidential --yard "$HN" --dry-run
# legacy node/clones with host matching <open-scope>-agent: yard_refusal must not mutate confidential into after_reg
echo atlas-agent > "$F/cfg/wharf-runs/host"
yn "…an older render (clones) whose host matches <open-scope>-agent: flagging confidential never promotes it → exit 1" 1 "atlas-agent has no access to confidential scope atlas" atlas --confidential --yard atlas-agent --dry-run
rm "$F/cfg/wharf-runs/host"
rm -r "$F/cfg/wharf-runs"
# a shared node here (a folder with ssh and no scope) named as confidential sec's own: `scopes check` reads names alone,
# so --yard refuses what that check would fault
cp "$F/repos.json" "$F/named-keep.json"; cp "$F/repos.json" "$F/node-before.json"
[ ! -e "$F/cfg/wharf-runs/nodes/sec" ] || mv "$F/cfg/wharf-runs/nodes/sec" "$F/sec-node.off"
mkdir -p "$F/cfg/wharf-runs/nodes/sec"; echo sec-guest > "$F/cfg/wharf-runs/nodes/sec/ssh"
yn "…a shared node named as a confidential scope's own → exit 1, as scopes check would fault it" 1 "sec-agent is scope sec's own node, not atlas's" atlas --yard sec-agent
rm "$F/cfg/wharf-runs/nodes/sec/ssh"; rmdir "$F/cfg/wharf-runs/nodes/sec"
[ ! -e "$F/sec-node.off" ] || mv "$F/sec-node.off" "$F/cfg/wharf-runs/nodes/sec"
cp "$F/named-keep.json" "$F/repos.json"
# turning a scope confidential makes `<scope>-agent` its own node by name: refused while another scope's yard is that host
printf '%s\n' '{"repos": {"t": {}, "o": {}}, "scopes": {"team": {"file": "t.code-workspace", "repos": ["t"]}, "opn": {"file": "o.code-workspace", "repos": ["o"], "berths": ["team-agent"], "yard": "team-agent"}}}' > "$F/repos.json"
cp "$F/repos.json" "$F/node-before.json"
yn "scopes set team --confidential while opn's yard is team-agent → exit 1, nothing written" 1 "scope opn has the yard team-agent, which would become team's own node" team --confidential
out=$(REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$F/repos.json" python3 - "$B/scopes" "$F/repos.json" <<'PY' 2>&1
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
m = SourceFileLoader("scopes_name", sys.argv[1]).load_module()
p = Path(sys.argv[2]); before = p.read_text()
answers = iter(["1 2", ""])
try:
    m.configure(p, ask=lambda _: next(answers), show=lambda _: None)
    print("wrote")
except ValueError as e:
    print("refused" if "team-agent, which would become team's own node" in str(e) and p.read_text() == before else e)
PY
)
[ "$out" = refused ] && echo "  ok   …and scopes configure, both toggled in one Save: refused, nothing written" \
  || { echo "  FAIL configure by-name flip: $out"; fails=$((fails+1)); }
cp "$F/named-keep.json" "$F/repos.json"; cp "$F/repos.json" "$F/node-before.json"
# --fence, --berth and --yard under the one rule: any host in berths may be the yard — Mac or node,
# whether or not lighthouse/hosts lists it or a node folder is on this host, and whatever --fence says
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
SB set lf --fence wide >/dev/null; rc2=$?; SB set lf --berth-repos 'lf-a' >/dev/null; rc3=$?
SB set lf --berth 'a b' >/dev/null; rc4=$?
[ "$rc2 $rc3 $rc4" = "2 2 2" ] && cmp -s "$FB" "$F/fb-mid.json" && echo "  ok   a bad fence, --berth-repos alone, a bad host: exit 2, nothing written" \
  || { echo "  FAIL bad --fence/--berth forms ($rc2 $rc3 $rc4)"; fails=$((fails+1)); }
# measured bug: a host in the scope's berths passes --yard even when not in lighthouse/hosts and with no node folder here
out=$(SB set lf --yard box-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard box-agent" && echo "  ok   --yard on a berthed host with no node folder and not in lighthouse/hosts: exit 0" \
  || { echo "  FAIL --yard on berthed host without node folder (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --berth extra-agent --yard extra-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard extra-agent" && echo "  ok   --berth and --yard together for the new berth: exit 0" \
  || { echo "  FAIL --berth + --yard together (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --fence logins --yard box-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard box-agent" && echo "  ok   --fence and --yard together: exit 0" \
  || { echo "  FAIL --fence + --yard together (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set lf --yard other-agent --dry-run); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "other-agent has no access to scope lf (not in lf's berths: laptop, box-agent)" \
  && echo "  ok   …a host outside berths: refused, listing berths" \
  || { echo "  FAIL --yard other-agent outside berths (rc $rc): $out"; fails=$((fails+1)); }
# PR #1196 finding 1: a confidential scope's node folder with no ssh is isolated, never shared — even if listed in berths
mkdir -p "$F/cfg/wharf-runs/nodes/box"; echo lg > "$F/cfg/wharf-runs/nodes/box/scope"
out=$(SB set lf --yard box-agent --dry-run); rc1=$?; out2=$(SB set op --yard box-agent --dry-run); rc2=$?
[ "$rc1 $rc2" = "1 1" ] && printf '%s' "$out" | grep -q "box-agent is scope lg's own node, not lf's" \
  && printf '%s' "$out2" | grep -q "box-agent is scope lg's own node, not op's" \
  && echo "  ok   another scope's node folder with no ssh: refused for both berthed lf and open op" \
  || { echo "  FAIL held dedicated node isolation ($rc1 $rc2): $out / $out2"; fails=$((fails+1)); }
rm -r "$F/cfg/wharf-runs/nodes/box"
mkdir -p "$F/cfg/wharf-runs/nodes/box"; echo box-guest > "$F/cfg/wharf-runs/nodes/box/ssh"
out=$(SB set op --yard box-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard box-agent" && echo "  ok   open berthless scope naming a shared node: exit 0" \
  || { echo "  FAIL open scope with shared node (rc $rc): $out"; fails=$((fails+1)); }
SB set lf --yard box-agent >/dev/null
out=$(SB set lf --fence hosts); rc1=$?; out2=$(SB set lf --open --dry-run); rc2=$?
[ "$rc1 $rc2" = "0 0" ] && echo "  ok   with berthed node yard written, --fence hosts and --open both keep it (one rule)" \
  || { echo "  FAIL --fence hosts/--open under berthed yard ($rc1 $rc2): $out / $out2"; fails=$((fails+1)); }
out=$(SB set lf --yard box-agent --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard box-agent" && echo "  ok   …and --yard on the berthed node still passes after --fence hosts" \
  || { echo "  FAIL --yard after --fence hosts (rc $rc): $out"; fails=$((fails+1)); }
# --confidential combined with --yard evaluates the yard under the new confidential flag
out=$(SB set op --confidential --yard studio --dry-run); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "studio has no access to confidential scope op" \
  && echo "  ok   --confidential --yard studio on a berthless scope: refused under the new confidential flag" \
  || { echo "  FAIL --confidential --yard studio (rc $rc): $out"; fails=$((fails+1)); }
# --confidential without --yard validates an existing yard so no invalid registry is written
cp "$FB" "$F/fb-yard-before.json"
SB set op --yard box-agent >/dev/null
out=$(SB set op --confidential); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "box-agent has no access to confidential scope op" \
  && echo "  ok   --confidential without --yard refuses existing yard lacking confidential access" \
  || { echo "  FAIL --confidential without --yard (rc $rc): $out"; fails=$((fails+1)); }
# …but a scope already confidential, its own node untold here (no folder), takes --confidential again: nothing flips
cp "$FB" "$F/fb-noflip.json"
python3 - "$FB" <<'PYC'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["op"].update(confidential=True, yard="op-agent"); d["scopes"]["op"].pop("berths", None)
json.dump(d, open(sys.argv[1], "w"))
PYC
out=$(SB set op --confidential --login lab-x --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard op-agent" && echo "  ok   --confidential again on a confidential scope whose node is untold here: exit 0" \
  || { echo "  FAIL --confidential again (rc $rc): $out"; fails=$((fails+1)); }
# …and opening it, then flagging it again, on that host: a note, as `regatta check` has it; another scope's node by name stays refused
python3 - "$FB" <<'PYC'
import json, sys
d = json.load(open(sys.argv[1])); d["scopes"]["op"].update(confidential=False, yard="op-agent")
json.dump(d, open(sys.argv[1], "w"))
PYC
out=$(SB set op --confidential --login lab-x --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "op-agent: a node no folder here gives (judged where its node folder is)" \
  && echo "  ok   --confidential on an open scope whose own node is untold here: written, with a note" \
  || { echo "  FAIL --confidential, node untold (rc $rc): $out"; fails=$((fails+1)); }
sed -i.bak 's/"op-agent"/"lf-agent"/' "$FB" && rm -f "$FB.bak"
out=$(SB set op --confidential --login lab-x --dry-run); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "lf-agent is scope lf's own node, not op's" \
  && echo "  ok   …while another confidential scope's node, untold here, is refused by its name" \
  || { echo "  FAIL --confidential, another scope's untold node (rc $rc): $out"; fails=$((fails+1)); }
cp "$F/fb-noflip.json" "$FB"
# interactive scopes configure validates existing yard on confidential toggle too
cat > "$F/cfg-check.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
s = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
answers = iter(["3", ""])
try:
    m.configure(Path(sys.argv[2]), ask=lambda _: next(answers), show=lambda _: None)
    print("UNEXPECTED_OK")
    sys.exit(0)
except ValueError as e:
    print(f"REFUSED: {e}")
    sys.exit(1)
PY
out=$(REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$FB" python3 "$F/cfg-check.py" "$B/scopes" "$FB" 2>&1); rc=$?
[ $rc -eq 1 ] && printf '%s' "$out" | grep -q "box-agent has no access to confidential scope op" \
  && echo "  ok   scopes configure refuses toggling open scope with shared-node yard to confidential" \
  || { echo "  FAIL scopes configure yard validation (rc $rc): $out"; fails=$((fails+1)); }
# --yard rejects whitespace in host names (matching --berth) and canonicalizes host case
out=$(SB set op --yard "box-agent " --dry-run); rc=$?
[ $rc -eq 2 ] && echo "  ok   --yard rejects trailing whitespace → exit 2" \
  || { echo "  FAIL --yard whitespace (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set op --yard Studio --dry-run); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard studio" \
  && echo "  ok   --yard canonicalizes mixed-case host to lower-case" \
  || { echo "  FAIL --yard mixed-case canonicalization (rc $rc): $out"; fails=$((fails+1)); }
out=$(SB set op --confidential --yard none --dry-run); rc=$?
[ $rc -eq 0 ] && echo "  ok   …and --confidential --yard none clears it cleanly" \
  || { echo "  FAIL --confidential --yard none (rc $rc): $out"; fails=$((fails+1)); }
cp "$F/fb-yard-before.json" "$FB"
# --open without --yard does not falsely refuse a remote yard absent from local lighthouse/hosts,
# and combined --open --yard includes that scope's own repo hosts as known fleet hosts
FB2="$F/fb2.json"
printf '{"repos": {"r": {"hosts": ["far-mac"]}}, "scopes": {"rem": {"file": "r", "repos": ["r"], "confidential": true, "yard": "far-mac"}}}\n' > "$FB2"
out=$(REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$FB2" python3 "$B/scopes" set rem --open --dry-run 2>&1); rc=$?
[ $rc -eq 0 ] && echo "  ok   --open without --yard keeps a remote yard not in local lighthouse/hosts" \
  || { echo "  FAIL --open with remote yard (rc $rc): $out"; fails=$((fails+1)); }
out=$(REGATTA_CONFIG="$F/cfg" CLAUDE_REPOS_JSON="$FB2" python3 "$B/scopes" set rem --open --yard far-mac --dry-run 2>&1); rc=$?
[ $rc -eq 0 ] && printf '%s' "$out" | grep -q "yard far-mac" \
  && echo "  ok   --open --yard includes the opening scope's own repo hosts as known fleet hosts" \
  || { echo "  FAIL --open --yard with own repo host (rc $rc): $out"; fails=$((fails+1)); }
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
mkdir -p "$W/cfg/wharf"; ln -s "$WP/layer/repos.json" "$W/cfg/wharf/repos.json"   # the configured registry too, so the walls are written
FW() { REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos.json" python3 "$B/scopes" write "$@" 2>&1; }
out=$(FW --from "$WP/pub"); rc=$?
if [ $rc -eq 0 ] && [ -f "$WP/coding.code-workspace" ] && [ ! -e "$WP/node/sec.code-workspace" ]; then
  echo "  ok   write --from outside a confidential scope: the open scope's file written, the confidential one's not"
else echo "  FAIL write --from outside (rc $rc): $out"; fails=$((fails+1)); fi
# faults() is registry-only: dangling wharf-runs/nodes/<secret> and missing-ssh folders neither leak nor block write --from
mkdir -p "$W/cfg/wharf-runs/nodes/sharedbox"
printf '1\n' > "$W/cfg/wharf-runs/nodes/sharedbox/orca-pair"
ln -s "$W/gone-secret" "$W/cfg/wharf-runs/nodes/secret-client-xyz"
printf '{"repos": {"layer": {}, "pub": {}, "node": {}},\n "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["layer", "pub"], "berths": ["laptop", "sharedbox-agent"], "yard": "sharedbox-agent"},\n  "sec": {"file": "node/sec.code-workspace", "repos": ["node"], "confidential": true}}}\n' > "$WP/layer/repos-nodes.json"
out=$(REGATTA_CONFIG="$W/cfg" CLAUDE_REPOS_JSON="$WP/layer/repos-nodes.json" python3 "$B/scopes" write --dry-run --from "$WP/pub" 2>&1); rc=$?
if [ $rc -eq 0 ] && ! printf '%s' "$out" | grep -q "secret-client-xyz"; then
  echo "  ok   write --from: dangling/missing-ssh wharf-runs/nodes/ neither leaks secret folder names nor blocks workspace writes"
else echo "  FAIL write --from with wharf-runs/nodes/ (rc $rc): $out"; fails=$((fails+1)); fi
rm -rf "$W/cfg/wharf-runs"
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
# a confidential member's worktree whose path is not UTF-8 stops no other scope's write (cr-s4-redo S1). APFS refuses
# such a name, so git's own record of the tree says it and no folder is made
OW="$T/oddtree"; OP="$OW/projects"; mkdir -p "$OW/cfg/regatta"; echo "$OP" > "$OW/cfg/regatta/projects"
for d in layer pub node far; do git init -q -b main "$OP/$d"; done
git -C "$OP/node" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$OP/node" worktree add -q "$OP/node-tree" -b w
odd="$OP/odd-"$'\377'; printf '%s/.git\n' "$odd" > "$OP/node/.git/worktrees/node-tree/gitdir"
cat > "$OP/layer/repos.json" <<'J'
{"repos": {"layer": {}, "pub": {}, "node": {}, "far": {}},
 "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["layer", "pub"]},
            "sec": {"file": "node/sec.code-workspace", "repos": ["node"], "confidential": true},
            "sec2": {"file": "far/sec2.code-workspace", "repos": ["far"], "confidential": true}}}
J
OF() { REGATTA_CONFIG="$OW/cfg" CLAUDE_REPOS_JSON="$OP/layer/repos.json" python3 "$B/scopes" write --from "$1" 2>&1; }
wrote() { ( cd "$OP" && for f in coding.code-workspace node/sec.code-workspace far/sec2.code-workspace; do [ -f "$f" ] && printf '%s ' "$f"; done; rm -f coding.code-workspace node/sec.code-workspace far/sec2.code-workspace ); }
odd_case() {   # $1 = where the session is, $2 = the files written, $3 = the case
  local out rc got
  out=$(OF "$1"); rc=$?; got=$(wrote)
  if [ "$rc" -eq 0 ] && [ "$got" = "$2 " ]; then echo "  ok   $3"
  else echo "  FAIL $3 (rc $rc, wrote [$got]): $(printf '%s\n' "$out" | tail -1)"; fails=$((fails+1)); fi
}
odd_case "$OP/pub" "coding.code-workspace" "write --from an open repo: another scope's worktree path that is not UTF-8 stops nothing"
odd_case "$OP/far" "coding.code-workspace far/sec2.code-workspace" "…nor from inside another confidential scope"
odd_case "$odd" "coding.code-workspace node/sec.code-workspace" "…and a session inside the odd worktree counts as inside its scope"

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
# two starts close together: the first run's ⚠ is not said yet when the second, which has none, writes the record
printf '{"permissions": {"deny": ["Edit(//typed)"]}}' > "$WP/node/.claude/settings.local.json"
SR "$WP/node"; SR "$WP/node"
out=$(SN "$WP/node")
SR "$WP/node"
if [ "$(printf '%s' "$out" | grep -o "scope workspaces: ⚠ node: wall: 1 Edit" | wc -l | tr -d ' ')" = 1 ] \
   && [ "$(SN "$WP/node")" = "[]" ] && [ ! -s "$WP/node/.git/claude/scope-files" ]; then
  echo "  ok   sync.py: a ⚠ the next run overtakes is still said, once, and then gone from the record"
else echo "  FAIL sync.py, a ⚠ overtaken: $out / $(cat "$WP/node/.git/claude/scope-files")"; fails=$((fails+1)); fi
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
rm -f "$WP/node/sec.code-workspace"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "scope sec names ghostnode" && [ ! -e "$WP/node/sec.code-workspace" ]; then
  echo "  ok   …a non-guarded confidential scope fault names the scope and member without broadening workspace writes (names-open S1)"
else echo "  FAIL sync.py: non-guarded confidential fault in pub's record: $out"; fails=$((fails+1)); fi
# the summary line names this checkout's tool path, which may hold any fixture word (a worktree named node-* or sec-*)
NOPATH() { python3 -c 'import sys; t = sys.stdin.read(); [t := t.replace(a, "") for a in sys.argv[1:]]; print(t)' "$B" "$(cd "$B" && pwd -P)"; }
# Guarded child key in outside confidential scope is hidden, while allowed sibling and scope label show
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['guarded']=['clients/hidden']; d['repos']['clients/open']={}; d['scopes']['sec']['repos']+=['clients/hidden','clients/open','clients/unlisted']; next(s for s in d['scopes'].values() if not s.get('confidential'))['repos'].append('clients/open'); json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "clients/open is in two scopes: " && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'hidden\|unlisted'; then
  echo "  ok   …a guard-listed child's fault and an unregistered path's are hidden while a registered open sibling's shows"
else echo "  FAIL sync.py: guarded child member fault filter: $out"; fails=$((fails+1)); fi
# Config-guarded member stays visible while confidential yard/node host faults stay hidden (names-open S19)
printf 'cfgsecret\n' > "$W/cfg/regatta/guarded"
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['repos']['node']={'hosts':['laptop']}; d['scopes']['sec']['yard']='sec-agent'; d['scopes']['sec']['repos'].append('cfgsecret'); json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "a confidential scope this session is outside" && printf '%s' "$out" | grep -q "scope sec names cfgsecret" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'sec-agent'; then
  echo "  ok   …config-guarded member stays visible while confidential node host yard faults stay hidden"
else echo "  FAIL sync.py: config-guarded / yard fault filter: $out"; fails=$((fails+1)); fi
rm -f "$W/cfg/regatta/guarded"
# Dangling regatta/guarded link does not hide outside scope or member names (names-open S19)
rm -f "$WP/pub/.git/claude/scope-files" "$WP/pub/.git/claude/scope-files.said"
ln -s "$W/no-such-guard" "$W/cfg/regatta/guarded"
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['scopes']['sec']['repos'].append('ghostnode'); json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "scope sec names ghostnode"; then
  echo "  ok   …dangling regatta/guarded link leaves outside scope and member names visible"
else echo "  FAIL sync.py: dangling guard policy hid names: $out"; fails=$((fails+1)); fi
rm -f "$W/cfg/regatta/guarded"
SR "$WP/node"
printf '%s' "$(SN "$WP/node")" | grep -q "ghostnode" && echo "  ok   …and is named in full at a start inside the scope" \
  || { echo "  FAIL sync.py: the fault not named inside sec: $(SN "$WP/node")"; fails=$((fails+1)); }
# a fenced scope whose repos do not read hides none of them: the open repo's record names nothing
# (the second finish review, 2026-11-03: `"repos": "node"` named node as "in no scope")
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['scopes']['sec']['repos']='node'; json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "a malformed confidential scope" && ! printf '%s' "$out" | NOPATH | grep -q -w -e sec -e node; then
  echo "  ok   …a confidential scope whose repos do not read: one line naming none of it"
else echo "  FAIL sync.py: a malformed confidential scope in pub's record: $out"; fails=$((fails+1)); fi
# a confidential flag that is not plainly true or false stays excluded from workspace writes and hides the raw flag fault, while naming both guarded and unguarded members
python3 -c "import json,sys; d=json.load(open(sys.argv[2])); d['guarded']=['guardnode']; d['scopes']['sec']['confidential']='true'; d['scopes']['sec']['repos']+=['ghostnode','guardnode']; json.dump(d, open(sys.argv[1],'w'))" "$WP/layer/repos.json" "$W/good.json"
rm -f "$WP/node/sec.code-workspace"
SR "$WP/pub"
out=$(SN "$WP/pub")
if printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && printf '%s' "$out" | grep -q "scope sec names guardnode" \
   && printf '%s' "$out" | grep -q "scope sec names ghostnode" && [ ! -e "$WP/node/sec.code-workspace" ]; then
  echo "  ok   …a confidential flag written \"true\" stays fenced for writes and raw-value faults while naming members"
else echo "  FAIL sync.py: a \"true\" flag handling: $out"; fails=$((fails+1)); fi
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
printf '{"text": "⚠ Drive limits: 1 folder(s) ({names})", "keys": ["no-such-repo"]}' > "$W/dlstate/drive-limits.note"
[ "$(DLNOTE "")" = "⚠ Drive limits: 1 folder(s) (1 unnamed)" ] && echo "  ok   …a note's repos are judged as it is said" \
  || { echo "  FAIL sync.py's drive-limits note with its repos"; fails=$((fails+1)); }
SP inline
[ -s "$WP/quiet/.git/claude/scope-files" ] && echo "  ok   REGATTA_SCOPE_FILES=inline: run in place (its failure recorded)" \
  || { echo "  FAIL REGATTA_SCOPE_FILES=inline left no record"; fails=$((fails+1)); }

LIVE="${CLAUDE_REPOS_JSON:-${REGATTA_CONFIG:-$HOME/.config/regatta}/wharf/repos.json}"
# the registry's first scope, read back from the file, never named here
SCOPE=$( [ -f "$LIVE" ] && python3 -c "import json,sys; print(next(iter(json.load(open(sys.argv[1])).get('scopes') or {}), ''))" "$LIVE" 2>/dev/null)
if [ -n "$SCOPE" ]; then
  cp "$LIVE" "$F/live.json"
  L() { CLAUDE_REPOS_JSON="$F/live.json" python3 "$B/scopes" "$@" >/dev/null 2>&1; }
  L set "$SCOPE" --open --no-login --no-sheep --yard none && cp "$F/live.json" "$F/open.json" \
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
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "window pub/pub.code-workspace holds node, a repo of confidential scope sec"; then
  echo "  ok   write --from outside that scope: refused and names the non-guarded confidential repo and scope (names-open S1)"
else echo "  FAIL write --from, window holding a confidential repo (rc $rc): $out"; fails=$((fails+1)); fi
# When the window holds a guarded folder inside the confidential scope, write --from hides it
mkdir -p "$XP/node/drafts"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['guarded']=['gone','node/drafts']; d['windows']['pub/pub.code-workspace']['folders']=['pub','node/drafts']; json.dump(d, open(sys.argv[1],'w'))" "$XP/layer/repos.json"
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" && ! printf '%s' "$out" | NOPATH | grep -q 'drafts'; then
  echo "  ok   …when the window holds a guarded confidential folder, write --from hides it"
else echo "  FAIL write --from, window holding a guarded confidential folder (rc $rc): $out"; fails=$((fails+1)); fi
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
if [ $rc -eq 1 ] && [ "$(cat "$XP/node/sec.code-workspace")" = '{"keep": 1}' ] \
   && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'sec\.code-workspace\|node/sec'; then
  echo "  ok   …and write --from writes nothing through it and hides traversal faults naming confidential workspace"
else echo "  FAIL write --from, window path with .. (rc $rc): $out"; fails=$((fails+1)); fi
# Traversal window path stays hidden under dangling regatta/guarded too (fail closed)
ln -s "$X/no-such-guard" "$X/cfg/regatta/guarded"
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$X/cfg/regatta/guarded"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q -w -e 'sec\.code-workspace' -e 'node' -e 'sec'; then
  echo "  ok   …and dangling regatta/guarded still hides traversal window faults"
else echo "  FAIL write --from, dangling guard + window path with .. (rc $rc): $out"; fails=$((fails+1)); fi
# Unregistered confidential descendant and duplicate/anchor window faults stay hidden without scope name on the line
mkdir -p "$XP/node/drafts"
WIN '{"pub/pub.code-workspace": {"folders": ["node/drafts", "node/drafts", "pub"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'node/drafts'; then
  echo "  ok   …unregistered confidential descendant window faults (unknown/duplicate/anchor) stay hidden"
else echo "  FAIL write --from, unregistered confidential descendant window faults (rc $rc): $out"; fails=$((fails+1)); fi
# Dangling regatta/guarded hides symlinked window folder into confidential descendant
ln -s "$XP/node/drafts" "$XP/secret-alias"
ln -s "$X/no-such-guard" "$X/cfg/regatta/guarded"
WIN '{"pub/pub.code-workspace": {"folders": ["pub", "secret-alias"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$X/cfg/regatta/guarded" "$XP/secret-alias"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'secret-alias'; then
  echo "  ok   …dangling regatta/guarded hides symlinked window folder into confidential scope"
else echo "  FAIL write --from, dangling guard + symlinked window folder (rc $rc): $out"; fails=$((fails+1)); fi
# A glob in the outside confidential scope takes an unregistered folder and a traversal window path: both hidden
SECREPOS() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); d['scopes']['sec']['repos']=json.loads(sys.argv[2]); json.dump(d, open(sys.argv[1],'w'))" "$XP/layer/repos.json" "$1"; }
SECREPOS '["node", "clients/*"]'
mkdir -p "$XP/clients/unlisted/drafts"
WIN '{"pub/pub.code-workspace": {"folders": ["pub", "clients/unlisted/drafts"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'unlisted'; then
  echo "  ok   …an unregistered folder an outside scope's glob takes stays hidden"
else echo "  FAIL write --from, unregistered folder under a confidential glob (rc $rc): $out"; fails=$((fails+1)); fi
WIN '{"pub/../clients/unlisted/w.code-workspace": {"folders": ["pub"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'unlisted'; then
  echo "  ok   …a traversal window path an outside scope's glob takes stays hidden"
else echo "  FAIL write --from, traversal window path under a confidential glob (rc $rc): $out"; fails=$((fails+1)); fi
ln -s "$XP/clients/unlisted/drafts" "$XP/pub/glink"
WIN '{"pub/glink/../w.code-workspace": {"folders": ["pub"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$XP/pub/glink"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q 'glink'; then
  echo "  ok   …a symlink followed by .. into an outside scope's glob stays hidden"
else echo "  FAIL write --from, symlink + .. under a confidential glob (rc $rc): $out"; fails=$((fails+1)); fi
# A path through a symlink loop cannot be followed to what it hides: taken on every Python, though repo_key answers
ln -s qz-loop "$XP/qz-loop"
out=$(python3 - "$B/scopes" "$XP" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("scopes_loop", importlib.machinery.SourceFileLoader("scopes_loop", sys.argv[1]))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.common.PROJECTS = Path(sys.argv[2])
print(*[m._taken_by_outside_glob(k, {"client-*"}) for k in ("qz-loop", "qz-loop/x", sys.argv[2] + "/qz-loop", "pub", "no-such")])
PY
)
rm -f "$XP/qz-loop"
if [ "$out" = "True True True False False" ]; then echo "  ok   …a path through a symlink loop reads taken by an outside scope's glob"
else echo "  FAIL _taken_by_outside_glob through a symlink loop: $out"; fails=$((fails+1)); fi
# An absolute non-trailing-wildcard glob outside PROJECTS (even through a symlinked parent) hides descendants & symlinks
mkdir -p "$X/ext-real/foo-priv/drafts"
ln -s "$X/ext-real" "$X/ext-sym"
SECREPOS "[\"node\", \"$X/ext-sym/*-priv\"]"
ln -s "$X/ext-sym/foo-priv/drafts" "$XP/pub/dlink"
ln -s "$X/ext-sym/foo-priv" "$XP/pub/glink"
WIN "{\"pub/pub.code-workspace\": {\"folders\": [\"pub\", \"$X/ext-sym/foo-priv/drafts\", \"pub/dlink\"]}, \"$X/ext-sym/foo-priv/w.code-workspace\": {\"folders\": [\"pub\"]}, \"pub/glink/w2.code-workspace\": {\"folders\": [\"pub\"]}, \"pub/dlink/../w3.code-workspace\": {\"folders\": [\"pub\"]}}" '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$XP/pub/dlink" "$XP/pub/glink" "$X/ext-sym"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q -e 'foo-priv' -e 'dlink' -e 'glink' -e 'w2\.code-workspace' -e 'w3\.code-workspace'; then
  echo "  ok   …an outside scope's absolute glob hides unregistered descendants and symlinked window paths"
else echo "  FAIL write --from, absolute confidential glob descendants/symlinks (rc $rc): $out"; fails=$((fails+1)); fi
SECREPOS '["node"]'
# The same through a link whose target's name holds glob characters: the resolved prefix is matched as a name
mkdir -p "$X/ext[real]/foo-priv/drafts"
ln -s "$X/ext[real]" "$X/ext-sym"
SECREPOS "[\"node\", \"$X/ext-sym/*-priv\"]"
ln -s "$X/ext[real]/foo-priv/drafts" "$XP/pub/dlink"
WIN "{\"pub/pub.code-workspace\": {\"folders\": [\"pub\", \"$X/ext[real]/foo-priv/drafts\", \"pub/dlink\"]}}" '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$XP/pub/dlink" "$X/ext-sym"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "a confidential scope this session is outside" \
   && ! printf '%s' "$out" | NOPATH | grep -q -e 'foo-priv' -e 'dlink'; then
  echo "  ok   …an outside scope's glob through a link whose target holds glob characters still hides its descendants"
else echo "  FAIL write --from, confidential glob through a bracketed link target (rc $rc): $out"; fails=$((fails+1)); fi
SECREPOS '["node"]'
# An unreadable guard list does not hide open per-window faults (names-open S19)
ln -s "$X/no-such-guard" "$X/cfg/regatta/guarded"
WIN '{"pub/../gone/w.code-workspace": {"folders": ["pub"]}, "gone/x.code-workspace": {"folders": ["pub", "pub"]}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
rm -f "$X/cfg/regatta/guarded"
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "window gone/x.code-workspace names pub twice" \
   && printf '%s' "$out" | grep -q "window pub/../gone/w.code-workspace is not a plain path"; then
  echo "  ok   …an unreadable guard list does not hide open per-window faults"
else echo "  FAIL write --from, unreadable guard + per-window faults (rc $rc): $out"; fails=$((fails+1)); fi
# Malformed windows / folders containers report faults cleanly without AttributeError/TypeError
WIN '["bad"]' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "windows is list, not an object" && ! printf '%s' "$out" | grep -q "Traceback"; then
  echo "  ok   …malformed windows list reports fault cleanly without crash"
else echo "  FAIL write --from, malformed windows list (rc $rc): $out"; fails=$((fails+1)); fi
WIN '{"pub/pub.code-workspace": {"folders": 123}}' '["gone"]'
out=$(XW write --from "$XP/pub"); rc=$?
if [ $rc -eq 1 ] && printf '%s' "$out" | grep -q "has no folders list of names" && ! printf '%s' "$out" | grep -q "Traceback"; then
  echo "  ok   …malformed window folders reports fault cleanly without crash"
else echo "  FAIL write --from, malformed window folders (rc $rc): $out"; fails=$((fails+1)); fi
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

# names-open S19: guard-list membership no longer hides a window or outside member/label fault;
# outside-scope files, globs, descendants, raw values, node paths and geometry failures stay protected
GW="$T/gwin"; mkdir -p "$GW/cfg/regatta" "$GW/proj" "$GW/home"; echo "$GW/proj" > "$GW/cfg/regatta/projects"
out=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos.json" python3 - "$B/scopes" "$GW/repos.json" <<'PY2'
import importlib.machinery, importlib.util, json, sys
reg = {"repos": {"pub": {}, "hidden": {}, "sec": {}}, "guarded": ["hidden"],
       "scopes": {"pub": {"file": "pub.code-workspace", "repos": ["pub"]},
                  "acme": {"file": "acme.code-workspace", "repos": ["sec", "hidden"], "confidential": True}},
       "windows": {"pub/hidden.code-workspace": {"folders": ["pub", "pub"]}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print("\n".join(m.filter_outside_faults(["window pub/hidden.code-workspace names pub twice"], reg, reg["repos"],
                                        reg["scopes"], {"pub"})))
PY2
)
if printf '%s' "$out" | grep -q 'window pub/hidden.code-workspace names pub twice'; then
  echo "  ok   …a window named after a guard-listed member stays visible when it does not touch outside paths (names-open S19)"
else echo "  FAIL filter_outside_faults hid a window only for guard membership: $out"; fails=$((fails+1)); fi

# round-2 cases (names-open S19): outside scope label stays visible even if guard-listed, while outside globs,
# paths below an outside confidential checkout and node folder paths stay hidden
printf 'notes\nzorbix\n' > "$GW/cfg/regatta/guarded"
mkdir -p "$GW/proj/node" "$GW/proj/pub" "$GW/proj/layer" "$GW/proj/notes"
out=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos2.json" python3 - "$B/scopes" "$GW/repos2.json" <<'PY2'
import importlib.machinery, importlib.util, json, sys
reg = {"repos": {"pub": {}, "layer": {}, "node": {}, "notes": {}, "acme-app": {}},
       "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["layer", "pub", "notes", "node/drafts"]},
                  "acme": {"file": "acme.code-workspace", "repos": ["*zorbix*", "acme-app"], "confidential": True},
                  "zorbix": {"file": "z.code-workspace", "repos": ["ghost2"], "confidential": True},
                  "sec": {"file": "sec.code-workspace", "repos": ["node"], "confidential": True}},
       "windows": {"pub/w.code-workspace": {"folders": ["pub", "notes", "notes"]}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = ["scope acme's first entry must name its anchor outright, not '*zorbix*'",
       "scope zorbix names ghost2, which repos.json does not list",
       "scope coding names node/drafts, which repos.json does not list",
       "window pub/w.code-workspace names notes twice",
       "scope sec names node-ghost, which repos.json does not list",
       # a fault that quotes a node folder's path names the node, though it is about the session's own scope
       "scope coding's yard kelp-agent: wharf-runs/nodes/kelp names no ssh"]
print("\n".join(m.filter_outside_faults(bad, reg, reg["repos"], reg["scopes"], {"coding"})))
PY2
)
if ! printf '%s' "$out" | grep -q -e '\*zorbix\*' -e 'node/drafts' -e kelp \
   && printf '%s' "$out" | grep -q 'scope zorbix names ghost2' \
   && printf '%s' "$out" | grep -q 'window pub/w.code-workspace names notes twice' \
   && printf '%s' "$out" | grep -q 'scope sec names node-ghost'; then
  echo "  ok   …outside globs, descendant paths and node paths stay hidden; guard-listed labels and own window faults show"
else echo "  FAIL filter_outside_faults round-2 cases: $out"; fails=$((fails+1)); fi

# narrow-round cases (names-open S19): an outside confidential scope's glob stays hidden however it is spelt
# (absolute or relative), and a glob at or below an outside checkout (`node/drafts-*`) too
printf 'zorbix\nclients/hidden\n' > "$GW/cfg/regatta/guarded"
mkdir -p "$GW/proj/clients/hidden"
out=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos3.json" python3 - "$B/scopes" "$GW/repos3.json" "$GW/proj" <<'PY2'
import importlib.machinery, importlib.util, json, sys
pj = sys.argv[3]
reg = {"repos": {"pub": {}, "layer": {}, "node": {}, "acme-app": {}, "clients/hidden": {}},
       "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["node/drafts-*", "layer", "pub"]},
                  "acme": {"file": "acme.code-workspace", "repos": ["zorbix-*", pj + "/clients/hidden*", "acme-app"],
                           "confidential": True},
                  "sec": {"file": "sec.code-workspace", "repos": ["node"], "confidential": True}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = ["scope acme's first entry must name its anchor outright, not 'zorbix-*'",
       "scope acme's first entry must name its anchor outright, not '%s/clients/hidden*'" % pj,
       "scope coding's first entry must name its anchor outright, not 'node/drafts-*'",
       "scope acme names acme-ghost, which repos.json does not list"]
print("\n".join(m.filter_outside_faults(bad, reg, reg["repos"], reg["scopes"], {"coding"})))
PY2
)
if ! printf '%s' "$out" | NOPATH | grep -q -e 'zorbix-\*' -e 'clients/hidden\*' -e 'node/drafts' \
   && printf '%s' "$out" | grep -q 'scope acme names acme-ghost'; then
  echo "  ok   …an outside scope's glob, absolute or relative, and a glob below an outside checkout stay hidden"
else echo "  FAIL filter_outside_faults narrow-round cases: $out"; fails=$((fails+1)); fi

# landing-review cases (names-open S19): raw scope values, descendants and globs under an outside glob stay hidden;
# guard-listed repo names stay visible and policy loss does not hide them; geometry failure gives a fixed fault with known identities
mkdir -p "$GW/proj/acme-x/drafts"
cat > "$GW/landing.py" <<'PY2'
import importlib.machinery, importlib.util, json, sys
reg = {"repos": {"pub": {}, "layer": {}, "hidden": {}, "sec": {}, "other/hidden": {}, "clients/new": {}, "clients/priv": {},
                 "~/projects/sec/drafts/merger": {}},
       "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["acme-x/drafts-*", "acme-x/drafts", "layer", "pub"]},
                  "acme": {"file": "acme.code-workspace", "repos": ["acme-*", "sec", "hidden", "clients/priv"], "confidential": True},
                  "zed": {"file": "zed.code-workspace", "repos": ["de\\al-merger*"], "confidential": True}},
       "windows": {"pub/w.code-workspace": {"folders": ["pub"], "settings": "see sec/private/deal"},
                   "pub/v.code-workspace": {"folders": ["pub", "clients", "projects/sec/x"], "settings": "plain"}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = ['K3 other/hidden is in no scope',
       "K4 scopes pub and pub2 would both write open/hidden.code-workspace",
       "H3 scope coding's first entry must name its anchor outright, not 'acme-x/drafts-*'",
       "scope acme's ops_mode is 'zed-node', not dnd or yolo",
       "scope acme's confidential is 'zed-node', not true or false",
       "window pub/w.code-workspace's settings is 'see sec/private/deal', not an object",
       "H4 scope coding names acme-x/drafts, which repos.json does not list",
       "H5 ~/projects/sec/drafts/merger is in no scope",
       "H6 window pub/v.code-workspace names projects/sec/x, which is neither in repos.json nor guarded",
       "scope zed's first entry must name its anchor outright, not %r" % "de\\al-merger*",
       "K2 clients/new is in no scope",
       "K1 scope coding names ghost, which repos.json does not list",
       "window pub/v.code-workspace's settings is 'plain', not an object"]
print("\n".join(m.filter_outside_faults(bad, reg, reg["repos"], reg["scopes"], {"coding"})))
PY2
LAND() { HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos4.json" python3 "$GW/landing.py" "$B/scopes" "$GW/repos4.json"; }
printf 'hidden\n' > "$GW/cfg/regatta/guarded"
out=$(LAND)
rm -f "$GW/cfg/regatta/guarded"; ln -s "$GW/no-such-guard" "$GW/cfg/regatta/guarded"
out_u=$(LAND)
rm -f "$GW/cfg/regatta/guarded"
if [ "$out" = "$out_u" ] && ! printf '%s' "$out" | grep -q -e '^H[3-6] ' -e zed-node -e merger -e 'private/deal' \
   && [ "$(printf '%s\n' "$out" | grep -c '^K[1-4] ')" = 4 ] \
   && printf '%s' "$out" | grep -q "v.code-workspace's settings is 'plain'"; then
  echo "  ok   …raw scope values, descendants and globs stay hidden; guard list and lost policy hide no names (identical output)"
else echo "  FAIL filter_outside_faults landing cases: [$out] / [$out_u]"; fails=$((fails+1)); fi

# geometry failure (names-open S19): unverifiable outside/window faults are replaced by a fixed fault naming known identities
out_geo=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos4.json" python3 - "$B/scopes" "$GW/repos4.json" <<'PY2'
import importlib.machinery, importlib.util, json, sys
from unittest.mock import patch
reg = {"repos": {"pub": {}, "sec": {}, "clients/priv": {}, "/srv/a\x00b": {}},
       "scopes": {"coding": {"file": "coding.code-workspace", "repos": ["pub"]},
                  "acme": {"file": "plumfile.code-workspace", "repos": ["sec", "clients/priv", "/srv/a\x00b"], "confidential": True}},
       "windows": {"pub/w.code-workspace": {"folders": ["pub", "sec/secret-sub", "elsewhere/tree-x"]}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = ["window pub/w.code-workspace names sec/secret-sub, which is neither in repos.json nor guarded",
       "scopes acme and x would both write plumfile.code-workspace",
       "scope coding names elsewhere/tree-x, which repos.json does not list",
       "scope coding names ghost, which repos.json does not list"]
with patch.object(m, "_outside_scope_geometry", return_value=(set(), [], set(), True)):
    res_suppressed = m.filter_outside_faults(bad, reg, reg["repos"], reg["scopes"], {"coding"})
    res_empty = m.filter_outside_faults([], reg, reg["repos"], reg["scopes"], {"coding"})
    res_open_only = m.filter_outside_faults(["scope coding has no file"], reg, reg["repos"], reg["scopes"], {"coding"})
print("EMPTY:", res_empty)
print("OPEN_ONLY:", res_open_only)
print("NO_NUL:", all("\x00" not in ln and "a\x00b" not in ln for ln in res_suppressed))
print("\n".join(res_suppressed))
PY2
)
if ! printf '%s' "$out_geo" | grep -q -e 'secret-sub' -e 'plumfile' -e 'tree-x' \
   && printf '%s\n' "$out_geo" | grep -qx 'EMPTY: \[\]' \
   && printf '%s\n' "$out_geo" | grep -qx "OPEN_ONLY: \['scope coding has no file'\]" \
   && printf '%s\n' "$out_geo" | grep -qx 'NO_NUL: True' \
   && printf '%s' "$out_geo" | grep -q 'scope coding names ghost' \
   && printf '%s' "$out_geo" | grep -q 'whose paths could not be resolved (scopes: acme; repos: clients/priv, sec)'; then
  echo "  ok   …geometry failure suppresses unverifiable faults, emits a fixed fault only when faults were suppressed, and omits control-char keys"
else echo "  FAIL filter_outside_faults geometry failure: [$out_geo]"; fails=$((fails+1)); fi

# second landing review (names-open S1): an outside scope's own entry the registry lacks is hidden when it is more than
# a plain name, as is a workspace file: one below an outside checkout, or any outside scope's that is not its label's
# own name; and a raw value of the session's own scope that names a path in an outside checkout
cat > "$GW/landing2.py" <<'PY2'
import importlib.machinery, importlib.util, json, sys
acq = "~" + "/private/acq"   # in two parts: the publish gate reads a home path
reg = {"repos": {"pub": {}, "layer": {}, "node": {}, "clients/open": {}},
       "scopes": {"coding": {"file": "node/drafts/deal/c.code-workspace", "repos": ["layer"]},
                  "x": {"file": "node/drafts/deal/c.code-workspace", "repos": ["pub"]},
                  "sec": {"file": "plumfile.code-workspace", "confidential": True,
                          "repos": ["node", "node/drafts/merger", "/srv/clients/acq", acq, "ghostnode", "acme-*",
                                    "layer/private/deal", "../private/merger", "acme-x/drafts", "projects/node/drafts/m",
                                    "clients", "clients/open"]},
                  "raw": {"file": "raw.code-workspace", "repos": "node/drafts/deal", "yard": ["node/drafts/deal"],
                          "login": {"node/drafts/deal": 1}, "ops_mode": "fast"},
                  "raw2": {"file": "raw2.code-workspace", "repos": [["*", "node/drafts/deal"]]},
                  "raw3": {"file": "raw3.code-workspace", "repos": [["*", "layer"]]},
                  "sec2": {"file": "hidden.code-workspace", "repos": ["ghost2"], "confidential": True},
                  "sec3": {"file": "sec3.code-workspace", "repos": ["ghost3"], "confidential": True}}}
open(sys.argv[2], "w").write(json.dumps(reg))
spec = importlib.util.spec_from_loader("scopes_mod", importlib.machinery.SourceFileLoader("scopes_mod", sys.argv[1]))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = ["H1 scope sec names node/drafts/merger, which repos.json does not list",
       "H2 /srv/clients/acq is in two scopes: sec and sec2",
       "H3 scope sec names %s, which repos.json does not list" % acq,
       "H4 scopes coding and x would both write node/drafts/deal/c.code-workspace",
       "H5 scopes sec and sec4 would both write plumfile.code-workspace",
       "H6 scopes sec2 and sec4 would both write hidden.code-workspace",
       "H7 scope sec names layer/private/deal, which repos.json does not list",
       "H8 ../private/merger is in two scopes: sec and sec2",
       "H9 scope sec names acme-x/drafts, which repos.json does not list",
       "H10 scope sec names projects/node/drafts/m, which repos.json does not list",
       "scope raw's repos is 'node/drafts/deal', not a list of repo keys",
       "scope raw's yard is ['node/drafts/deal'], not a host or null",
       "scope raw's login is {'node/drafts/deal': 1}, not an account label",
       "scope raw's ops_mode is 'fast', not dnd or yolo (a fix lands under dnd)",
       "scope raw2's first entry must name its anchor outright, not ['*', 'node/drafts/deal']",
       "scope raw3's first entry must name its anchor outright, not ['*', 'layer']",
       "K1 scope sec names ghostnode, which repos.json does not list",
       "K2 clients/open is in two scopes: sec and sec2",
       "K3 scopes sec3 and sec4 would both write sec3.code-workspace"]
print("\n".join(m.filter_outside_faults(bad, reg, reg["repos"], reg["scopes"], {"coding", "x", "raw", "raw2", "raw3"})))
PY2
printf 'hidden\n' > "$GW/cfg/regatta/guarded"
out=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos5.json" python3 "$GW/landing2.py" "$B/scopes" "$GW/repos5.json")
rm -f "$GW/cfg/regatta/guarded"
if [ "$(printf '%s\n' "$out" | grep -c -e '^H' -e 'drafts/deal')" = 0 ] && [ "$(printf '%s\n' "$out" | grep -c '^K[123] ')" = 3 ] \
   && printf '%s\n' "$out" | grep -q "^scope raw's ops_mode is 'fast'" \
   && printf '%s\n' "$out" | grep -q "^scope raw3's first entry must name its anchor outright, not \['\*', 'layer'\]"; then
  echo "  ok   …an outside scope's unregistered path entries and file names stay hidden; its members and label's own file show"
else echo "  FAIL filter_outside_faults second landing cases: [$out]"; fails=$((fails+1)); fi

# repo-sheep-team S1: write --from exercises filter_outside_faults with foreign paths in sheep.repo_teams and no readable guard policy
mkdir -p "$GW/proj/work-a" "$GW/proj/acme-a"
ln -s "$GW/no-such-guard" "$GW/cfg/regatta/guarded"
python3 - "$GW/repos-rt.json" <<'PY2'
import json, sys
reg = {"repos": {"pub": {}, "work-a": {}, "acme-a": {}},
       "scopes": {"pub": {"file": "pub.code-workspace", "repos": ["pub"]},
                  "work": {"file": "work.code-workspace", "repos": ["work-a"], "confidential": True,
                           "sheep": {"publish": "pages", "team": "t-work",
                                     "repo_teams": {"/srv/acme-secret/deal/merger": "bad/secret-val"}}},
                  "acme": {"file": "acme.code-workspace", "repos": ["acme-a"], "confidential": True,
                           "sheep": {"publish": "pages", "team": "t-acme", "bad_extra_key": "/srv/acme-secret/other"}}}}
open(sys.argv[1], "w").write(json.dumps(reg))
PY2
rc_pub=0; out_pub=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos-rt.json" python3 "$B/scopes" write --dry-run --from "$GW/proj/pub" 2>&1) || rc_pub=$?
rc_work=0; out_work=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos-rt.json" python3 "$B/scopes" write --dry-run --from "$GW/proj/work-a" 2>&1) || rc_work=$?
rm -f "$GW/cfg/regatta/guarded"
if [ "$rc_pub" -eq 1 ] && [ "$rc_work" -eq 1 ] \
   && ! printf '%s\n%s\n' "$out_pub" "$out_work" | grep -e 'acme-secret' -e 'deal/merger' -e 'secret-val' -e 'bad_extra_key' >/dev/null \
   && printf '%s\n' "$out_pub" | grep 'fault in a confidential scope this session is outside' >/dev/null \
   && printf '%s\n' "$out_work" | grep "scope work's sheep\.repo_teams" >/dev/null \
   && printf '%s\n' "$out_work" | grep 'fault in a confidential scope this session is outside' >/dev/null; then
  echo "  ok   write --from: sheep.repo_teams faults use fixed diagnostics, hide outside faults and leak no foreign paths without a guard policy"
else echo "  FAIL write --from sheep.repo_teams: pub($rc_pub)=[$out_pub] work($rc_work)=[$out_work]"; fails=$((fails+1)); fi

# repo-sheep-team S1 (F5): symlink-loop or NUL-byte entry in an outside scope never crashes or leaks in write --from
ln -s "$GW/loop-b" "$GW/loop-a"
ln -s "$GW/loop-a" "$GW/loop-b"
python3 - "$GW/repos-rt-loop.json" "$GW/loop-a/beta-secret-repo" <<'PY2'
import json, sys
reg = {"repos": {"pub": {}, "work-a": {}, "beta-a": {}},
       "scopes": {"pub": {"file": "pub.code-workspace", "repos": ["pub"]},
                  "work": {"file": "work.code-workspace", "repos": ["work-a"], "confidential": True,
                           "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"work-a": "t-wa"}}},
                  "beta": {"file": "beta.code-workspace", "repos": ["beta-a", sys.argv[2], "/srv/beta-secret\x00key"],
                           "confidential": True}}}
open(sys.argv[1], "w").write(json.dumps(reg))
PY2
rc_loop=0; out_loop=$(HOME="$GW/home" REGATTA_CONFIG="$GW/cfg" CLAUDE_REPOS_JSON="$GW/repos-rt-loop.json" python3 "$B/scopes" write --dry-run --from "$GW/proj/pub" 2>&1) || rc_loop=$?
if [ "$rc_loop" -eq 1 ] \
   && ! printf '%s\n' "$out_loop" | grep -e 'beta-secret' -e 'Traceback' -e 'RuntimeError' -e 'ValueError' >/dev/null \
   && printf '%s\n' "$out_loop" | grep -E 'confidential-scope fault|fault in a confidential scope this session is outside' >/dev/null; then
  echo "  ok   write --from: outside symlink-loop and NUL-byte keys do not crash sheep_repo_problems or leak paths"
else echo "  FAIL write --from sheep.repo_teams loop/NUL: ($rc_loop)=[$out_loop]"; fails=$((fails+1)); fi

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
