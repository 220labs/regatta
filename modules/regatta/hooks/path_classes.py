"""The judges and leak gates, shared by classes.sh and review-gate's small lane.

The caller supplies the file set and reader: the check reads disk; a review reads
git trees, so a branch cannot remove its own protection. No config or IO at import.
"""
import ast
import re
from pathlib import PurePosixPath

JUDGES = ("modules/wharf-runs/bin/autofinish", "modules/wharf-runs/bin/autofinish-run", "modules/wharf-runs/bin/dispatch",
          "modules/wharf/libexec/pr", "modules/wharf/bin/review-gate", "modules/wharf-runs/bin/check",
          "modules/wharf-runs/bin/wharf", "modules/keel/bin/keel", "modules/lighthouse/bin/account",
          "modules/aurora/bin/weekly-run", "modules/helm/libexec/skipper-run", "modules/atlas/bin/layer-check")
# The overlay's own gates, in the repo bin/autofinish calls its launcher (the overlay checkout's folder):
# hooks/, which every session runs, and the launcher, which must not widen itself unwatched (bin/autofinish's
# header says why each is here). bin/autofinish lands by them; review-gate's lane keeps them on the full review.
LAUNCHER_GATES = ("hooks/", "bin/autofinish", "skills/finish/", "skills/autofinish/", "bin/review-gate",
                  "bin/pr", "bin/keel", "bin/memo", "bin/account", "repos.json", ".claude/workflow.json",
                  "bootstrap.sh", "templates/code/git-hooks/")
REF = re.compile(r'(?:common\.tool|peer|tool)\("([^"]+)"|BIN / "([^"]+)"|HERE, "([^"]+)"|HERE / "([^"]+)"'
                 r'|(?:SourceFileLoader|load_source)\("[^"]+",\s*(?:str\()?[^,)]*?"([^"]+)"|^\s*import ([A-Za-z_]+)\b'
                 r'|^\s*from ([A-Za-z_]+) import', re.M)
SH = re.compile(r'\$\{?[A-Za-z_]+\}?/((?:bin|gate|libexec|hooks|lib)/[A-Za-z0-9_.-]+)')
# a shell's own lookup, `$(tool x)` / `$(peer x)`: weekly-run runs tend this way (landing review, finding 2)
SHTOOL = re.compile(r'\$\((?:tool|peer) ([A-Za-z0-9_.-]+)')
# a path joined from the module's own parts: `HERE.parent / "libexec" / "helm"` (stalls_tick.py, ask)
JOIN = re.compile(r'"(bin|gate|libexec|hooks|lib)"\s*[/,]\s*"([A-Za-z0-9_.-]+)"')
# A sibling named from the script's own folder: `$(dirname "$0")/x` and
# `$(cd "$(dirname "$0")" && pwd)/x` (check runs check_ci.py and check_scope.py so).
SHDIR = re.compile(r'dirname "?\$0"?\)(?:"\s*&&\s*pwd\))?"?/([A-Za-z0-9_.-]+)')
# A path spelt from the repo root by parts: os.path.join("modules", "m", "bin", "x") (pr's SCOPE_TOOL).
MODJOIN = re.compile(r'"modules"\s*,\s*"([a-z0-9-]+)"\s*,\s*"(bin|gate|libexec|hooks|lib)"\s*,\s*"([A-Za-z0-9_.-]+)"')
# A file beside another path's folder: `lm.parent / "todo-md"` (pr's restack lint) and
# `Path(__file__).resolve().parent / "reef"` (hosts): a sibling first, then any module's file of that name.
PARENT = re.compile(r'\.parent\s*/\s*"([A-Za-z0-9_.-]+)"')
# A core verb run through the core's front door, `tool("regatta") + ["limit", …]` (reef writes limits so): missed
# until landing-rest's review, which is how libexec/limit read as no judge's.
VERB = re.compile(r'tool\("regatta"\)\s*\+\s*\["([a-z][a-z0-9-]*)"')
QUOTED = re.compile(r'"([A-Za-z_][A-Za-z0-9_.-]*)"')   # a sibling folder named in a string is loaded whole (harness's adapters)


def module_source(name):
    parts = PurePosixPath(name).parts
    return (len(parts) >= 4 and parts[0] == "modules" and parts[2] in ("bin", "gate", "hooks", "lib", "libexec")
            and "__pycache__" not in parts)


def spec_sources(text):
    """Literal Python filenames reachable from each spec's path expression and its local assignments."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {PurePosixPath(p).name for p in re.findall(r'["\']([^"\']+\.py)["\']', text)}
    found = set()
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    for scope in scopes:
        nodes, queue = [], list(scope.body)
        while queue:
            node = queue.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            nodes.append(node)
            queue.extend(ast.iter_child_nodes(node))
        assignments = {}
        for node in nodes:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assignments.setdefault(target.id, []).append(node.value)
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and isinstance(node.target, ast.Name):
                assignments.setdefault(node.target.id, []).append(node.value)

        def filenames(expr, seen):
            if isinstance(expr, ast.Name):
                if expr.id in seen:
                    return set()
                return set().union(*(filenames(value, seen | {expr.id}) for value in assignments.get(expr.id, ())))
            if isinstance(expr, ast.Constant) and isinstance(expr.value, str) and expr.value.endswith(".py"):
                return {PurePosixPath(expr.value).name}
            return set().union(*(filenames(child, seen) for child in ast.iter_child_nodes(expr))) if expr else set()

        for node in nodes:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "spec_from_file_location":
                path = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "location"), None)
                found.update(filenames(path, set()))
    return found


class PathClasses:
    def __init__(self, files, read, leaks=()):
        self.every = {p for p in files if module_source(p)}
        self.read = read
        self.by_name = {}
        self.packages = {}   # a package's name: its folders (each holding __init__.py), with the trailing slash
        for p in sorted(self.every):
            self.by_name.setdefault(PurePosixPath(p).name, []).append(p)
            if p.endswith("/__init__.py"):
                folder = p[:-len("__init__.py")]
                self.packages.setdefault(PurePosixPath(folder).name, []).append(folder)
        self.missing = [j for j in JUDGES if j not in self.every]
        self.judges = self.walk(j for j in JUDGES if j in self.every)
        # Follow every import, including one off the list: the check reports it,
        # and the lane keeps it protected until the list is repaired.
        self.leaks = self.walk((p for p in self.every if leaks and p.startswith(tuple(leaks))), imports=True)

    def edges(self, p, imports=False):
        """Every module file `p` imports or execs, by the patterns above (over-approximated): a miss here is a
        judge's tool the check never requires on the list, and since S6 one the small lane reviews once. `imports`:
        only what it imports or loads into its own process (`import`, `from … import`, SourceFileLoader, the core's
        load_source and a file's `_load_source` copy of it)."""
        text = self.read(p)
        here, mod = PurePosixPath(p).parent, "/".join(p.split("/")[:2])
        found = []

        def named(name):   # a sibling first, then any module's file of that name
            n = name if "." in name or name in self.by_name else name + ".py"
            sib = (here / n).as_posix()
            hits = [sib] if sib in self.every else self.by_name.get(n, [])
            # a package of that name (`import X` loads X/__init__.py, which wins over X.py on the same path): every file
            # in its folder, so a branch adding a package that shadows a judge's module is a judge's path too
            # (S6's landing review, its third item (closed by overhead-roi S5): modules/wharf/lib/core_path/__init__.py beside core_path.py)
            if "." not in name:
                hits += [f for d in self.packages.get(name, ()) for f in self.every if f.startswith(d)]
            return hits

        for m in REF.finditer(text):
            if imports and not any(m.groups()[4:]):
                continue
            found += named(next(g for g in m.groups() if g))
        if "spec_from_file_location" in text:
            for name in spec_sources(text):
                found += named(name)
        if imports:
            return set(found) - {p}
        for m in PARENT.finditer(text):   # the name as spelt: a folder part ("bin") matches no file
            sib = (here / m.group(1)).as_posix()
            found += [sib] if sib in self.every else self.by_name.get(m.group(1), [])
        for m in SH.finditer(text):   # a shell's path: this module's file first, then any module's
            own = "%s/%s" % (mod, m.group(1))
            found += [own] if own in self.every else [r for r in self.every if r.endswith("/" + m.group(1))]
        for m in SHTOOL.finditer(text):
            found += self.by_name.get(m.group(1), [])
        for m in VERB.finditer(text):
            found += self.by_name.get(m.group(1), [])
        for m in JOIN.finditer(text):
            found += [r for r in ["%s/%s/%s" % (mod, m.group(1), m.group(2))] if r in self.every]
        for m in SHDIR.finditer(text):
            found += [r for r in [(here / m.group(1)).as_posix()] if r in self.every]
        for m in MODJOIN.finditer(text):
            found += [r for r in ["modules/%s/%s/%s" % m.groups()] if r in self.every]
        for name in set(QUOTED.findall(text)):
            d = (here / name).as_posix() + "/"
            found += [r for r in self.every if r.startswith(d)]
        return set(found) - {p}

    def walk(self, roots, imports=False):
        seen, queue = set(), list(roots)
        while queue:
            p = queue.pop()
            if p not in seen:
                seen.add(p)
                queue.extend(self.edges(p, imports) - seen)
        return seen

    def tables(self):
        # Data read with open() has no import edge (classes.sh's table case).
        return {"modules/%s/settings/models.json" % m for p in self.leaks
                for m in re.findall(r'module_table\(\s*"([a-z0-9-]+)"', self.read(p))}

    def protected(self):
        return self.judges | self.leaks | self.tables() | {"modules/regatta/tests/classes.sh"}
