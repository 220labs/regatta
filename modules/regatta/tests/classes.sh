#!/usr/bin/env bash
# The list's own cases, apart from the core's suite so they sit on autofinish_exclude (the autofinish-exclude
# landing review, finding 20: a case in a file off the list can be weakened by a sweep's landing):
# coverage (every live path is on autofinish_exclude), class 1 (every file a judge loads is on it) and
# class 2 (every file a leak gate loads is on autofinish_leaks). Reads the tree, git log and the caller's
# config dir's `regatta/overlay` marker; writes nothing. check.sh runs it.
#   bash modules/regatta/tests/classes.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
[ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "regatta's classes" "$0" ${1+"$@"} || exit 2
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
fails=0

# `.claude/workflow.json`'s `autofinish_exclude` is hand-kept: a path a live hook or an overlay shim runs from
# this checkout, missing from it, lands through autofinish unreviewed (the B4-fixes review, 2026-10-20: the core's
# `hooks/` since B1, plumb's and atlas's hooks and `lib/` since B8 and B10). Live = every file under
# `modules/*/gate|hooks|lib|shell` (class 3 at least; a `libexec/` file is a job's unless a judge loads it, which
# the class-1 case below catches: sextant's `sextant-run` left the list at autofinish-exclude S2);
# a shim the overlay made with a flag (`--hook`, `--deny`: wired into the hooks);
# a `bin/<name>` or `libexec/<name>` that docs/contract/autofinish.md's "The gated tools" section names (moved there from AGENTS.md's
# autofinish bullet, agents-md-cap, 2026-12-13: that doc is on autofinish_exclude, so a change to the list gets the
# top-tier review). A plain shimmed tool is not live by itself (those that gate or write live state are named in that
# list), so it is counted, not failed.
# The overlay is the `regatta/overlay` marker of the caller's config dir (check.sh passes the caller's, not its scratch ones);
# absent (CI, whose job sets its own REGATTA_CONFIG, and the public twin): the shim half is skipped.
echo "autofinish_exclude covers every live path"
out=$(python3 -I - "$ROOT" "${REGATTA_CONFIG:-}" "$HOME" <<'PY'
import json, os, re, sys
root = sys.argv[1]
wf = os.path.join(root, ".claude", "workflow.json")
if not os.path.isfile(wf):
    print("SKIP no .claude/workflow.json in this tree (the public twin has none)")
    print("RESULT none")
    sys.exit(0)
exclude = tuple(json.load(open(wf)).get("autofinish_exclude") or ())
live = {}
def rel(path): return os.path.relpath(path, root)
for d in sorted(os.listdir(os.path.join(root, "modules"))):
    for sub in ("gate", "hooks", "lib", "shell"):
        top = os.path.join(root, "modules", d, sub)
        for dp, _, ns in os.walk(top):
            for n in ns:
                live.setdefault(rel(os.path.join(dp, n)), "a gate, hook, lib or shell file")
    # a module's `limits` file: the core's live_keys reads it in every hook, and it names the keys a live/ file may
    # stand over (live-limits review, round 2: a data file a judge reads, which no import shows)
    if os.path.isfile(os.path.join(root, "modules", d, "limits")):
        live.setdefault("modules/%s/limits" % d, "a limits file every hook's core reads")
gated, no_list = os.path.join(root, "docs", "contract", "autofinish.md"), []
# the list moved, its heading changed or it reads no tool: no silent empty list (the twin exits above, with no workflow.json)
text = open(gated).read() if os.path.isfile(gated) else None
m = re.search(r"^## The gated tools\n.*?(?=^## |\Z)", text, re.S | re.M) if text is not None else None
names = sorted(set(re.findall(r"`((?:bin|libexec)/[A-Za-z0-9_.-]+)`", m.group(0)))) if m else []
if text is None:
    no_list.append("docs/contract/autofinish.md is missing: the gated tools' list")
elif not m:
    no_list.append("docs/contract/autofinish.md has no \"## The gated tools\" section")
elif not names:
    no_list.append("docs/contract/autofinish.md's \"## The gated tools\" section names no `bin/<name>` or `libexec/<name>`")
for name in names:
    for d in sorted(os.listdir(os.path.join(root, "modules"))):
        f = "modules/%s/%s" % (d, name)
        if os.path.isfile(os.path.join(root, f)):
            live.setdefault(f, "a tool the gated list names")
config, home = sys.argv[2] or os.path.join(sys.argv[3], ".config", "regatta"), sys.argv[3]
try:
    with open(os.path.join(config, "regatta", "overlay"), encoding="utf-8-sig") as fh:
        coding = next((l.strip() for l in fh if l.strip()), "")
except OSError:
    coding = ""
if coding == "~" or coding.startswith("~/"):
    coding = home + coding[1:]
plain = []
if not os.path.isdir(coding):
    print("SKIP no overlay is named: the shim half is not checked")
else:
    pat = re.compile(r"Made by `regatta shim ((?:--[a-z-]+ )*)(\S+?)`")
    for sub in ("bin", "hooks", "shell"):
        for dp, _, ns in os.walk(os.path.join(coding, sub)):
            for n in sorted(ns):
                try:
                    head = open(os.path.join(dp, n), errors="replace").read(2000)
                except OSError:
                    continue
                m = pat.search(head)
                if not m or not os.path.isfile(os.path.join(root, m.group(2))):
                    continue
                flags, path = m.group(1).strip(), m.group(2)
                if flags:
                    live.setdefault(path, "a shim wired as a hook (%s)" % flags)
                elif path not in live:
                    plain.append(path)
bad = no_list + ["%s (%s)" % (p, why) for p, why in sorted(live.items()) if not p.startswith(exclude)]
plain = [p for p in sorted(set(plain)) if not p.startswith(exclude) and "/tests/" not in p]
if plain:
    print("NOTE %d shimmed tools land through autofinish, by the gated list's rule: %s"
          % (len(plain), " ".join(os.path.basename(p) for p in plain)))
print("%d live paths read" % len(live))
print("RESULT " + ("; ".join(bad) or "none"))
PY
)
printf '%s\n' "$out" | grep -v '^RESULT ' | sed 's/^/    /'
check "$(printf '%s\n' "$out" | sed -n 's/^RESULT //p')" none "no live path lies outside autofinish_exclude"

# Class 1 (docs/autofinish-exclude-2026-10-23.md S1): the judges — the tools that decide what lands,
# what runs unattended and on which login — and every file they import or exec, transitively. A wrong
# one fails unseen, so each must sit on autofinish_exclude: a judge that loads a file off the list
# lands that file unwatched and with it the judgement. The walk over-approximates (a name matched in
# any module counts) and fails closed: a judge that is gone is a finding, never a shorter walk.
# Edges: common.tool("x") / peer("x") / tool("x"), BIN / "x", HERE, "x", HERE / "x", SourceFileLoader's
# path, `import x` / `from x import` of a module file, a shell's "$VAR/bin|libexec|hooks|lib/x" and `$(tool x)` / `$(peer x)`.
# It also prints G1's count: the landings of the last 7 days on HEAD that touched the list (a
# session trailer is one landing, else one committer second), the number S2 and S7 move.
echo "class 1: the judges and what they load are all on autofinish_exclude"
out=$(python3 -I -B - "$ROOT" <<'PY'
import json, os, re, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[1])
wf = root / ".claude" / "workflow.json"
if not wf.is_file():
    print("SKIP no .claude/workflow.json in this tree (the public twin has none)")
    print("RESULT none")
    sys.exit(0)
exclude = tuple(json.loads(wf.read_text()).get("autofinish_exclude") or ())
sys.path.insert(0, str(root / "modules/regatta/hooks"))
from path_classes import JUDGES, PathClasses, module_source
every = {f.relative_to(root).as_posix() for f in (root / "modules").rglob("*")
         if f.is_file() and module_source(f.relative_to(root).as_posix())}
leaks = tuple(p for p in json.loads(wf.read_text()).get("autofinish_leaks") or () if isinstance(p, str) and p)
classes = PathClasses(every, lambda p: (root / p).read_text(errors="replace"), leaks)
seen, lseen, missing = classes.judges, classes.leaks, classes.missing
edges = classes.edges
off = sorted(p for p in seen if not p.startswith(exclude))
# Class 2 (finding 3): the leak gates take their fence from the core and its loaders, so a file a leak gate
# imports, off autofinish_leaks, lets a yes at the brief loosen the fence unattended. Walked from every file
# on the key, and since S6 followed further through an import off it (the lane keeps such a file on the full
# review until the list is repaired); each import off the key is a finding. A tool a gate only runs is printed,
# not failed: most name a path in a message or count slots; one whose answer is the gate's verdict is listed
# by hand (account_guard runs `account allowed`, so `account` is on the key).
loff = {p for p in lseen if not p.startswith(leaks)} if leaks else {"no autofinish_leaks in .claude/workflow.json"}
ran = sorted({os.path.basename(c) for p in lseen for c in edges(p) - edges(p, imports=True) if not c.startswith(leaks)})
print("%d files in class 2 from autofinish_leaks; run, not imported, off it: %s" % (len(lseen), " ".join(ran) or "none"))
print("LEAKS " + ("; ".join(sorted(loff)) or "none"))
print("%d files in class 1 from %d judges" % (len(seen), len(JUDGES) - len(missing)))
try:   # G1: what the list holds for the owner's tap this week
    log = subprocess.run(["git", "-C", str(root), "log", "--first-parent", "HEAD", "--since=%d" % (time.time() - 7 * 86400),
                          "--format=%x00%ct%x01%(trailers:key=Claude-Session,valueonly,separator=)%x02",
                          "--name-only", "--no-renames"], capture_output=True, text=True, timeout=60).stdout
    landings = {}
    for chunk in log.split("\x00")[1:]:
        head, _, names = chunk.partition("\x02")
        ct, _, sid = head.partition("\x01")
        landings.setdefault(sid.strip() or "t" + ct, set()).update(n for n in names.split("\n") if n.strip())
    held = sum(1 for v in landings.values() if any(n.startswith(exclude) for n in v))
    print("G1: %d of %d landings on HEAD in the last 7 days touched autofinish_exclude" % (held, len(landings)))
except (OSError, subprocess.SubprocessError) as e:
    print("G1: not counted (%s)" % type(e).__name__)
print("RESULT " + ("; ".join(["judge gone: " + j for j in missing] + off) or "none"))
PY
)
printf '%s\n' "$out" | grep -v '^RESULT \|^LEAKS ' | sed 's/^/    /'
check "$(printf '%s\n' "$out" | sed -n 's/^RESULT //p')" none "every file a judge loads lies on autofinish_exclude"
leaks=$(printf '%s\n' "$out" | sed -n 's/^LEAKS //p')
check "${leaks:-none}" none "every file a leak gate loads lies on autofinish_leaks"

# A leak gate's own table is live too: council reads which vendor each arm sends to from wharf's settings/models.json
# (gate.module_table), so a branch flipping a row there would land unattended past both lists (the council's third
# landing review, finding 9). Every module table a file on autofinish_leaks names is on both.
echo "every module table a leak gate reads is on both lists"
out=$(python3 -I - "$ROOT" <<'PY'
import json, os, re, sys
root = sys.argv[1]
wf = os.path.join(root, ".claude", "workflow.json")
if not os.path.isfile(wf):
    print("none")
    sys.exit(0)
w = json.load(open(wf))
lists = {k: tuple(w.get(k) or ()) for k in ("autofinish_exclude", "autofinish_leaks")}
miss = set()
for dp, _, ns in os.walk(os.path.join(root, "modules")):
    for n in ns:
        f = os.path.relpath(os.path.join(dp, n), root)
        if not f.startswith(lists["autofinish_leaks"]) or not lists["autofinish_leaks"]:
            continue
        try:
            text = open(os.path.join(root, f), encoding="utf-8").read()
        except (OSError, UnicodeDecodeError):
            continue
        for m in set(re.findall(r'module_table\(\s*"([a-z0-9-]+)"', text)):
            t = "modules/%s/settings/models.json" % m
            if os.path.isfile(os.path.join(root, t)):
                miss |= {"%s off %s (read by %s)" % (t, k, f) for k, v in lists.items() if not t.startswith(v)}
print("; ".join(sorted(miss)) or "none")
PY
)
check "$out" none "every module table a leak gate reads (gate.module_table) lies on autofinish_exclude and autofinish_leaks"

# The list shrinks to the gates (embark 2026-11-02 D3-A; landing-rest, 2026-11-11): an entry under a folder entry
# holds nothing the folder does not, and only makes the list read longer than it is (three hooks under their
# module's `hooks/` and trimlib.py under plumb's `lib/` until then). A name that merely starts like another
# (`bin/autofinish-run` beside `bin/autofinish`) is kept: it names a judge on its own.
echo "no entry of autofinish_exclude lies under one of its folder entries"
out=$(python3 -I - "$ROOT" <<'PY'
import json, os, sys
wf = os.path.join(sys.argv[1], ".claude", "workflow.json")
ex = json.load(open(wf)).get("autofinish_exclude") or () if os.path.isfile(wf) else ()
dirs = [e for e in ex if e.endswith("/")]
print("; ".join(sorted("%s (under %s)" % (e, d) for e in ex for d in dirs if e != d and e.startswith(d))) or "none")
PY
)
check "$out" none "no entry of autofinish_exclude lies under one of its folder entries"

echo "dynamic spec loaders: computed paths remain import and leak edges"
out=$(python3 -I -B - "$ROOT" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / "modules/regatta/hooks"))
from path_classes import PathClasses
guard, target = "modules/lighthouse/hooks/secrets_guard.py", "modules/regatta/hooks/nolookup.py"
sample = 'import importlib.util as loader\nmessage = "bulletin.py"\nspec = loader.spec_from_file_location("stub", env["STUB"])\ndef load():\n    message = "bulletin.py"\n    path = join(base, "hooks", "nolookup.py")\n    return loader.spec_from_file_location("nas", path)\ndef message():\n    return "bulletin.py"\n'
files = {guard: sample, target: "", "modules/atlas/hooks/bulletin.py": ""}
classes = PathClasses(files, files.__getitem__, (guard,))
assert classes.edges(guard, imports=True) == {target}
assert target in classes.leaks   # removing explicit coverage must still leave a detectable leak edge
wf = root / ".claude/workflow.json"
if wf.is_file() and (root / guard).is_file():
    config = json.loads(wf.read_text())
    classes = PathClasses(files, lambda p: (root / p).read_text(), (guard,))
    assert target in classes.edges(guard, imports=True) and target in classes.leaks
    assert any(target.startswith(p) for p in config["autofinish_leaks"])
print("ok")
PY
)
check "$out" ok "a variable spec path is detected, unrelated function paths are not, and nolookup is protected"

[ "$fails" -eq 0 ] && echo "classes: all ok" || echo "classes: $fails failed"
[ "$fails" -eq 0 ]
