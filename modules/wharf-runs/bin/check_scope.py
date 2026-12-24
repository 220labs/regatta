#!/usr/bin/env python3
"""check_scope — which of the check line's commands a branch's change reaches.

    CHECK_CMDS="<one command a line>" check_scope.py <checkout> <base> "<changed paths, one a line>"

Prints a `SCOPE<tab><said>` line, then one `RUN<tab><why>` or `SKIP<tab><why>` per command, in order.
The rules are `check`'s header (its scope paragraphs): a module's suite runs when the module changed, or one it
uses (its plugin.json dependencies, followed through, or a module its files name by path, one hop);
a sharded suite (`tests/check.sh --shard <name>`, where `check.sh` answers `--list-shards`) runs when the
module changed outside `tests/`, one of that shard's own scripts (or a `tests/` file no shard owns) changed,
or a peer named by the module's files outside `tests/`, its shared `tests/check.sh` runner, its declared
dependencies, or that shard's scripts changed (ci-linux-scope S3);
a change outside modules/ (bar docs/, .claude/rules/'s Markdown (the traps, read by no suite; traps-scoped,
2026-12-08) and .github/, though .github/ci/ counts: the shares' scripts and list, which wharf's and wharf-runs'
suites test; free CI's S2, 2026-11-04) runs the whole line; check.yml,
check-linux.yml, types.yml and automerge.yml run wharf's suite, which reads them. A path under an in_place entry the base's own .gitignore
ignores (wharf's `pr route` calls such an entry local state: a scope pass's records, landed through their own
records PR) reaches no suite either, as docs/ does (evolve-in-place's landing review, 2026-12-04: regatta's records PRs
ran the whole line); the base is CHECK_SCOPE_BASE, else the <base> argument where it names a commit, and the judge is
`pr`'s base_ignores, the one pr route, review-gate and build-review read; anything that does not read keeps the
whole line. bro's sidecar (bro/ and .bro/, the builder pilot's) reaches no module's suite either, as docs/ does,
where the line has the sidecar command (the one naming .github/ci/bro.sh), and runs that command, a SKIP for any
other change (the pilot's CI, 2026-12-07: a bro/ pull request ran every suite). Moved out of `check`'s heredoc
(2026-10-30) so the Linux PR trigger (.github/workflows/check-linux.yml) asks the same question.

A repo's own scope map (check-scope-repos, 2026-11-24; regatta#159's reader on today's code) scopes a line that
is not one suite per module, or adds to the module rule: CHECK_MAP holds the text of `.claude/check-scope.json`,
CHECK_MAP_SRC the name it is said by (`.claude/check-scope.json`, or `origin/main:.claude/check-scope.json`
unattended). The caller reads it, from the ref its check line came from, so a branch cannot widen its own skips;
with CHECK_MAP_SRC unset no map is read and the verdicts are the module rule's alone (share.sh's callers: regatta's
PR CI is unchanged). The map: {"commands": {"<command>": ["<glob>", …]}, "untested": ["<glob>", …]}. A key names a
command of the line as `check --only` does (its script's path, that path's `~` spelling, its basename, the
basename without .sh, or the whole command); its globs are the paths that command covers, fnmatch's (a `*` crosses `/`; a trailing `/` stands
for the folder's every file). A command the map names runs when a changed path matches one of its globs and is a
SKIP otherwise; a command it names nowhere runs every time; a changed path that no command's globs and no
`untested` glob match runs the whole line, so a wrong or stale map fails safe (the map itself, changed, is such a
path unless a glob claims it). With a map, the module rule covers only the modules/<m>/ that hold
.claude-plugin/plugin.json where the map was read (CHECK_MAP_REF, the ref, unattended; else the checkout), and
places a module's paths only where the line holds that module's own suite (a module without one leaves its paths to
the map, its dependents' suites still following it), so a
plain modules/ folder (a Terraform repo's) or one a branch adds is a path like any other, and the two add up: a
command runs when the module rule or the map runs it, and a path runs the whole line when neither places it. The
module rule's leniency for docs/, .github/ and root Markdown is the map's to give: with a map, such a path the map
leaves unplaced runs the whole line too. A map that cannot be read runs the whole line, said; a key naming no
command of the line is a `NOTE<tab><text>` line after the verdicts. No line printed holds a line break.
"""
import fnmatch, json, os, re, subprocess, sys
wt, base, changed = sys.argv[1], sys.argv[2], [p for p in sys.argv[3].split("\n") if p]
cmds = [l for l in os.environ.get("CHECK_CMDS", "").split("\n") if l.strip()]   # in the environment: argv holds the paths
mapsrc, mapref = os.environ.get("CHECK_MAP_SRC", ""), os.environ.get("CHECK_MAP_REF", "")
def plugin_mods():
    """with a map: the modules/<m>/ holding .claude-plugin/plugin.json where the map was read, None unreadable"""
    if mapref:
        try:
            out = subprocess.run(["git", "-C", wt, "ls-tree", "-r", "--name-only", mapref, "--", "modules"],
                                 capture_output=True, text=True, check=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        return sorted({m.group(1) for m in (re.match(r"modules/([^/]+)/\.claude-plugin/plugin\.json$", l) for l in out.split("\n")) if m})
    d = os.path.join(wt, "modules")
    return sorted(x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x, ".claude-plugin", "plugin.json"))) if os.path.isdir(d) else []
if mapsrc:
    mods = plugin_mods(); modrepo = bool(mods)
else:
    modrepo = os.path.isdir(os.path.join(wt, "modules"))
    mods = sorted(d for d in os.listdir(os.path.join(wt, "modules")) if os.path.isdir(os.path.join(wt, "modules", d))) if modrepo else []
def declared(m):
    """m's plugin.json dependencies, every name (a module since removed still counts)"""
    try:
        return list(json.load(open(os.path.join(wt, "modules", m, ".claude-plugin/plugin.json"))).get("dependencies") or [])
    except Exception:
        return []
def suite_of(c):
    for w in c.split():
        m = re.match(r"modules/([^/]+)/tests/", w)
        if m and m.group(1) in mods: return m.group(1)
    return None
notes = []   # said after the verdicts, whatever they are
def local_state():
    """The base's in_place entries its own .gitignore ignores, each as `<entry>/`; [] where any of it does not read
    (no commit, no workflow.json, a judge that fails), which keeps the whole line for such a path."""
    ref = os.environ.get("CHECK_SCOPE_BASE") or base
    try:
        git = lambda *a: subprocess.run(["git", "-C", wt, *a], capture_output=True, text=True, timeout=60)
        if git("rev-parse", "-q", "--verify", ref + "^{commit}").returncode:
            return []
        wf = git("show", ref + ":.claude/workflow.json")
        entries = json.loads(wf.stdout).get("in_place") if wf.returncode == 0 else None
        if not entries or not isinstance(entries, list) or any(not isinstance(e, str) or not e.strip("/") for e in entries):
            return []
        import importlib.machinery, importlib.util
        src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "wharf", "libexec", "pr")
        ld = importlib.machinery.SourceFileLoader("check_scope_pr", src)
        pr = importlib.util.module_from_spec(importlib.util.spec_from_loader("check_scope_pr", ld))
        ld.exec_module(pr)  # cq: path-load wharf's pr has no .py name to import by
        return [e.strip("/") + "/" for e in pr.base_ignores(ref, list(entries), cwd=wt)]
    except (Exception, SystemExit):  # noqa: BLE001  # cq: broad-except a judge that fails keeps the whole line
        return []
_LOCAL = []
def local_path(p):
    """p lies under an in_place entry the base ignores (read once, and only for a path nothing else placed)"""
    if not _LOCAL:
        _LOCAL.append(local_state())
    return any(p.startswith(e) for e in _LOCAL[0])
def say(line, verdicts):
    one = lambda t: re.sub(r"[\r\n]+", " ", t)   # a map's key or a path may hold a line break: one line each, always
    print("SCOPE\t" + one(line))
    for v in verdicts: print(one(v))
    for x in notes: print("NOTE\t" + one(x))
if mods is None:
    why = "the modules of %s could not be read" % mapref
    say("the whole line: " + why, ["RUN\t" + why] * len(cmds)); sys.exit(0)
if not changed:
    say("the whole line: nothing changed since %s" % base, ["RUN\tnothing changed since %s" % base] * len(cmds)); sys.exit(0)
home = os.environ.get("HOME", "")
def script_of(c):
    """check's script_of: the first word with a / or a .sh/.py ending (a NAME=value assignment skipped), a lead
    of `~`, `$HOME` or `${HOME}` before a slash expanded as bash will, else the first word"""
    ws = c.split()
    for w in ws:
        if re.match(r"[A-Za-z_][A-Za-z0-9_]*=", w): continue
        lead = re.match(r"(~|\$HOME|\$\{HOME\})/", w)
        if lead: return home + w[len(lead.group(1)):]
        if "/" in w or w.endswith((".sh", ".py")): return w
    return ws[0] if ws else ""
# cover: command index -> the globs the map gives it; untested: paths no command needs
cover, untested = {}, []
if mapsrc:
    try:
        mp = json.loads(os.environ.get("CHECK_MAP", ""))
        if not isinstance(mp, dict): raise ValueError("not a JSON object")
        cmap, untested = mp.get("commands", {}), mp.get("untested", [])
        if not (isinstance(cmap, dict) and isinstance(untested, list) and all(isinstance(g, str) for g in untested)
                and all(isinstance(v, list) and all(isinstance(g, str) for g in v) for v in cmap.values())):
            raise ValueError('not {"commands": {name: [glob, …]}, "untested": [glob, …]}')
    except (ValueError, RecursionError) as e:   # a JSONDecodeError is a ValueError
        why = "%s could not be read (%s)" % (mapsrc, e)
        say("the whole line: " + why, ["RUN\t" + why] * len(cmds)); sys.exit(0)
    globs = lambda gs: [g + "*" if g.endswith("/") else g for g in gs]
    untested = globs(untested)
    for key, gs in cmap.items():
        hit = False
        for i, c in enumerate(cmds):
            sc = script_of(c); b = os.path.basename(sc)
            # as --only: the script's path, its `~` spelling, its basename, that without .sh, the whole command
            tilde = "~" + (sc[len(home):] if home and sc.startswith(home) else sc)
            if key in (sc, tilde, b, b[:-3] if b.endswith(".sh") else b, c):
                cover.setdefault(i, []).extend(globs(gs)); hit = True
        if not hit: notes.append("%s names %s, which the check line has not" % (mapsrc, key))
matches = lambda p, gs: any(fnmatch.fnmatchcase(p, g) for g in gs)
# bro's sidecar: its paths, and the command that checks them (a word of the line, guarded or not)
SIDECAR = ("bro/", ".bro/")
# a root file -> the modules whose own suites read it from the tree (the module rule's leniency: with a map, the map
# places it). .helloworld/ needs no row: a dot folder named for a module is that module's (below). helm's
# test_backlog_course reads the file's autofinish_exclude too (the S1 review); a reader with no suite in the line is
# skipped, the core's always has one
ROOT_READERS = {".claude/workflow.json": ("regatta", "helm")}
sidecar_cmd = lambda c: re.search(r"(^|\s)\.github/ci/bro\.sh(;|\s|$)", c) is not None
side = None   # the first changed sidecar path
# a line with no sidecar command (a fork, another repo) leaves bro/ a plain path, which runs the whole line; the
# checkout's own script counts too, as the line's guard runs the command wherever it is: share.sh's scope and
# linux-ids and pr's scope_silent pass the Linux list alone, which never holds that line-<n> command
has_side = any(sidecar_cmd(c) for c in cmds) or os.path.isfile(os.path.join(wt, ".github/ci/bro.sh"))
claimed, mapped = {}, []   # claimed: command index -> the first changed path its globs match; mapped: paths the map placed
# own: modules whose own suite runs; non_test_own: changed outside tests/; deep: changes other modules' suites follow
own, non_test_own, deep, roots, why_all = set(), set(), set(), False, None
# with a map, the module rule places a module's paths only where the line holds that module's own suite: a module
# whose suite is not on the line (a repo whose line is one runner) leaves its paths for the map to place, or the
# whole line runs; its dependents still follow it
suited = {suite_of(c) for c in cmds} if mapsrc else set(mods)
for p in changed:
    hits = [i for i, gs in cover.items() if matches(p, gs)]
    for i in hits: claimed.setdefault(i, p)
    placed = bool(hits) or matches(p, untested)
    if modrepo:
        m = re.match(r"modules/([^/]+)/(.*)", p)
        if m and (not mapsrc or m.group(1) in mods):
            name, rest = m.group(1), m.group(2)
            own.add(name)
            # the module's CHANGELOG.md is shard-neutral: beside a test edit it keeps that edit's shards (ci-solid S13)
            if not rest.startswith("tests/") and rest != "CHANGELOG.md": non_test_own.add(name)
            # a suite or prose is the module's own; modules/regatta/tests/lib/ (shared suite helpers, S6), a skill or an agent is behaviour another suite may read
            own_test = rest.startswith("tests/") and not (name == "regatta" and rest.startswith("tests/lib/"))
            if name not in mods or not (own_test or (rest.endswith(".md") and not rest.startswith(("skills/", "agents/")))): deep.add(name)
            if not mapsrc or name in suited: continue
        # with a map, the sidecar's paths are the map's to place, as docs/ is
        if p.startswith(SIDECAR) and not mapsrc and has_side: side = side or p; continue
        m = re.match(r"\.([^/]+)/", p)
        if m and m.group(1) in mods and m.group(1) in suited: own.add(m.group(1)); non_test_own.add(m.group(1)); continue
        # the two check workflows are wharf's suite's input (its roads and trigger cases read them, free CI's S2),
        # and so are types.yml, whose two scripts test_quality runs (code-quality S14), and automerge.yml, which
        # test_repos puts through github-repo's lander-hold repair
        if p in (".github/workflows/check.yml", ".github/workflows/check-linux.yml", ".github/workflows/types.yml",
                 ".github/workflows/automerge.yml") and "wharf" in suited:
            own.add("wharf"); non_test_own.add("wharf"); continue
        # a root file only these modules' suites read from the tree (every other suite meets the name in its own
        # fixture): the core's classes.sh reads .claude/workflow.json's autofinish_exclude. Before, it ran the whole
        # line as a path outside modules/, and a module's new gated tool edits it in the same change (AGENTS.md)
        # (docs/ci-churn-2026-12-13.md)
        readers = [n for n in ROOT_READERS.get(p, ()) if n in suited]
        if "regatta" in readers and not mapsrc:
            own.update(readers); non_test_own.update(readers); continue
        # .github/ci/ holds share.sh and its list (.circleci/ until S2, where it ran the whole line): still does
        rootmd = "/" not in p and p.endswith(".md")
        if rootmd: roots = True
        # with a map, this leniency is the map's to give: a path it leaves unplaced runs the whole line below
        # .claude/rules/*.md, the traps (traps-scoped, 2026-12-08), is read by no suite; quality reads it on every change
        rules = p.startswith(".claude/rules/") and p.endswith(".md")
        if (rootmd or rules or p.startswith("docs/") or (p.startswith(".github/") and not p.startswith(".github/ci/"))) and not mapsrc: continue
        if not mapsrc and not placed and local_path(p): continue
    if placed: mapped.append(p)
    else: why_all = why_all or p
if why_all:
    why = ("%s changed, which no command in %s claims" % (why_all, mapsrc) if mapsrc
           else "%s changed, outside modules/" % why_all)
    say("the whole line: " + why, ["RUN\t" + why] * len(cmds)); sys.exit(0)
names = sorted(set(mods) | own)
def peer_pattern(m):
    peers = [re.escape(x) for x in names if x != m]
    # Also read pathlib joins such as B.parents[1] / "peer/bin" (group 2); mentions_in keeps one only off a
    # modules folder, never off a config or log root (common.CONFIG / "lighthouse" / …: a key, not a use).
    return re.compile(r'''(?:(?:modules|\.\.)/(%s)|/\s*['"](%s))(?![\w-])''' % (("|".join(peers),) * 2)) if peers else None
MODULE_ROOT = re.compile(r"""(?:\bmodules['"]?|\bparents\[\d+\]|\bparent)$""")
def module_join(text, at):
    """whether the pathlib join at `at` (its `/`) starts from a modules folder (`… / "modules"`, `X.parents[2]`,
    `X.parent`): a join off a config or log root (`common.CONFIG / "lighthouse"`) is a key named like a module"""
    left = text[text.rfind("\n", 0, at) + 1:at].rstrip()
    while left.endswith(")") and "(" in left:   # Path(__file__).resolve().parent.parent → its last segment
        left = left[:-1].rstrip()
    return bool(MODULE_ROOT.search(left))
def mentions_in(paths, pat):
    out = set()
    if not pat: return out
    for p in paths:
        try:
            if os.path.getsize(p) > 2_000_000: continue
            with open(p, "rb") as fh: text = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        for mt in pat.finditer(text):
            if mt.group(1): out.add(mt.group(1))
            elif module_join(text, mt.start()): out.add(mt.group(2))
    return out
def mentions(m):
    """the modules m's files (not Markdown) name by path"""
    pat = peer_pattern(m)
    if not pat: return set()
    paths = []
    # a suite names a peer as `modules/<peer>` or `$D/../<peer>/` (sextant's principal.sh runs wharf's council
    # that way): both read as a use, which errs only towards RUN (free-ci S3's finish review)
    for root, dirs, files in os.walk(os.path.join(wt, "modules", m)):
        dirs[:] = [d for d in dirs if not d.startswith(".") or d == ".claude-plugin"]
        for f in files:
            if not f.endswith(".md"): paths.append(os.path.join(root, f))
    out = mentions_in(paths, pat)
    out.discard(m); return out
def declared_closure(m):
    seen, todo = set(), [m]
    while todo:
        x = todo.pop()
        for d in declared(x) if x in mods else []:
            if d not in seen and d != m: seen.add(d); todo.append(d)
    return seen
def reach(m):
    """what m's suite may see change: its declared dependencies, followed through, and what its own
    files name by path (one hop: a loose mention followed through would reach everything)"""
    seen = declared_closure(m) | mentions(m)
    seen.discard(m); return seen
universal = [m for m in mods if all(m in declared(x) for x in mods if x != m)]   # the core: every other module declares it
run_why = {}
def module_why(m):
    if m in run_why: return run_why[m]
    if m in own: w = "modules/%s changed" % m
    else:
        hit = sorted(reach(m) & deep)
        if hit: w = "uses modules/%s, changed" % hit[0]
        elif m in universal and (own or deep): w = "modules/%s checks every module" % m
        elif roots and not declared(m): w = "a root Markdown file changed, which modules/%s checks" % m
        else: w = None
    run_why[m] = w
    return w
def shard_of(c):
    s = suite_of(c)
    if not s or not re.search(r"(?:^|\s)modules/%s/tests/check\.sh(?=[ ;}]|$)" % re.escape(s), c):
        return None
    m = re.search(r"\s--shard\s+([a-z0-9-]+)(?=[ ;}]|$)", c)
    return (s, m.group(1)) if m else None
# a test script carrying this line judges the real tree's shard set (test_check.sh, test_shards.sh): any change
# under its module's tests/ reaches its shard, as every change there did before per-shard scope (S3's review)
SHARD_JUDGE = "check-scope: judges every shard's scripts"
def shard_scripts(tests_dir, scripts):
    """The shard's scripts and their delegates, followed through, each file visited once even through cycles: a
    script that resolves its own folder (`dirname`) delegates to every tests/ file it names after a `/`, whatever
    the spelling (`$(dirname "$0")/x.sh`, `"$D/x.py"`, `$B/../tests/x.py`), as tools/scope_replay.py's rule reads it"""
    try: local = sorted(f for f in os.listdir(tests_dir) if os.path.isfile(os.path.join(tests_dir, f)))
    except OSError: local = []
    stems, files, seen = set(), [], set()
    todo = [os.path.join(tests_dir, sc + ext) for sc in scripts for ext in (".sh", ".py", "")]
    while todo:
        p = todo.pop()
        if p in seen or not os.path.isfile(p): continue
        seen.add(p); files.append(p)
        f = os.path.basename(p); stems.update((f, re.sub(r"\.(sh|py)$", "", f)))
        try:
            with open(p, "rb") as fh: text = fh.read().decode("utf-8", "replace")
        except OSError: continue
        if "dirname" in text:
            todo.extend(os.path.join(tests_dir, x) for x in local if "/" + x in text)
    return stems | set(scripts), files
shard_cache = {}
def shard_info(m):
    """Per-shard scope inputs for a module whose tests/check.sh supports --list-shards, or None to fall back."""
    if m in shard_cache: return shard_cache[m]
    script = os.path.join(wt, "modules", m, "tests", "check.sh")
    try:
        if not os.path.isfile(script) or b"--list-shards)" not in open(script, "rb").read():
            shard_cache[m] = None; return None
        r = subprocess.run(["bash", script, "--list-shards"], cwd=wt, capture_output=True, text=True,
                           timeout=30, stdin=subprocess.DEVNULL)
        if r.returncode != 0: shard_cache[m] = None; return None
        shards = {}
        for line in r.stdout.splitlines():
            if not line.strip(): continue
            name, scripts = line.split("\t", 1)
            shards[name] = [x.split(":", 1)[0] for x in scripts.split()]
        if not shards: shard_cache[m] = None; return None
    except (OSError, ValueError, subprocess.SubprocessError):
        shard_cache[m] = None; return None
    m_root = os.path.join(wt, "modules", m)
    # The runner explicitly names peers resolved by common.tool(), shared by every shard.
    shared_paths = [script]
    for root, dirs, files in os.walk(m_root):
        is_top = os.path.abspath(root) == os.path.abspath(m_root)
        dirs[:] = [d for d in dirs if (not is_top or d != "tests") and (not d.startswith(".") or d == ".claude-plugin")]
        for f in files:
            if not f.endswith(".md"): shared_paths.append(os.path.join(root, f))
    pat = peer_pattern(m)
    shared_reach = declared_closure(m) | mentions_in(shared_paths, pat)
    shared_reach.discard(m)
    all_scripts = {sc for ss in shards.values() for sc in ss}
    own_stems, shard_reach, judges = {}, {}, set()
    tests_dir = os.path.join(m_root, "tests")
    for name, scripts in shards.items():
        own_stems[name], files = shard_scripts(tests_dir, scripts)
        sr = shared_reach | mentions_in(files, pat)
        sr.discard(m)
        shard_reach[name] = sr
        for f in files:
            try:
                if SHARD_JUDGE.encode() in open(f, "rb").read(): judges.add(name); break
            except OSError: pass
    shard_cache[m] = (own_stems, all_scripts, shard_reach, judges)
    return shard_cache[m]
def shard_why(m, sh):
    info = shard_info(m)
    if info is None or sh not in info[0]: return module_why(m)
    own_stems, all_scripts, shard_reach, judges = info
    if m in non_test_own: return "modules/%s changed" % m
    if m in own:
        prefix = "modules/%s/tests/" % m
        tests_changed = False
        for p in changed:
            if not p.startswith(prefix): continue
            tests_changed = True
            if sh in judges: return "%s changed, and %s-%s judges every shard's scripts" % (p, m, sh)
            rel = p[len(prefix):]
            stem = re.sub(r"\.(sh|py)$", "", rel) if "/" not in rel else None
            keys = {rel, stem}   # helm's --list-shards names some scripts with their extension
            if stem is None or keys & own_stems[sh] or not keys & all_scripts:
                return "%s changed" % p
        if not tests_changed: return "modules/%s changed" % m   # its CHANGELOG.md alone: every shard, as before
    hit = sorted(shard_reach[sh] & deep)
    if hit: return "uses modules/%s, changed" % hit[0]
    if m in universal and (own or deep): return "modules/%s checks every module" % m
    if roots and not declared(m): return "a root Markdown file changed, which modules/%s checks" % m
    return None
out = []
for i, c in enumerate(cmds):
    sh = shard_of(c)
    s = sh[0] if sh else suite_of(c)
    why = shard_why(sh[0], sh[1]) if sh else (module_why(s) if s is not None else None)
    if why is not None: out.append("RUN\t" + why)
    elif i in claimed: out.append("RUN\t%s changed, which %s gives it" % (claimed[i], mapsrc))
    elif i in cover: out.append("SKIP\tno change in what %s gives it since %s" % (mapsrc, base))
    elif sh: out.append("SKIP\tno change in %s-%s's scripts or what it uses since %s" % (sh[0], sh[1], base))
    elif s is not None: out.append("SKIP\tno change under modules/%s or what it uses since %s" % (s, base))
    elif modrepo and not mapsrc and sidecar_cmd(c):
        out.append("RUN\t%s changed, which bro's sidecar check reads" % side if side
                   else "SKIP\tno change under bro/ or .bro/ since %s" % base)
    elif modrepo: out.append("RUN\tnot a module's suite: runs every time")
    else: out.append("RUN\tnot in %s: runs every time" % mapsrc)
n = sum(1 for v in out if v.startswith("RUN"))
what = ["modules/" + m for m in sorted(own)] + (["a root Markdown file"] if roots else []) + ([side] if side else [])
if mapped: what.append(mapped[0] + (" and %d more" % (len(mapped) - 1) if len(mapped) > 1 else ""))
say("%d of %d script(s): %s changed since %s" % (n, len(cmds), ", ".join(what), base), out)
