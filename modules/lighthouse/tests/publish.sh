#!/usr/bin/env bash
# Tests for bin/publish — a scratch projects folder, a scratch NAS and a scratch Drive, each with
# its two shares (named by the config dir's lighthouse/shares). No network, nothing outside a
# scratch dir.   bash modules/lighthouse/tests/publish.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'chmod -R u+w "$T" 2>/dev/null; rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
yes_if() { if [ "$1" "$2" ]; then echo yes; else echo no; fi; }

unset CLAUDE_REPOS_JSON   # the gate reads the registry: this suite's config dir has none, so nothing is confidential
export PUBLISH_PROJECTS="$T/projects" PUBLISH_NAS="$T/nas" PUBLISH_DRIVE="$T/drive" PUBLISH_STATE="$T/state" REGATTA_CONFIG="$T/config"
mkdir -p "$(cfg_own lighthouse)"; printf 'data:share_d\nvault:share_v\n' > "$(cfg_own lighthouse/shares)"
P="$T/projects"; N="$T/nas"; D="$T/drive"
mkdir -p "$N/share_d" "$N/share_v" "$D/share_d" "$D/share_v"
mkdir -p "$P/repo/docs" "$P/repo/log/2026" "$P/repo/.claude/worktrees/topic/docs" "$P/outside-ok"
echo "alpha" > "$P/repo/docs/a.md"
echo "wt" > "$P/repo/.claude/worktrees/topic/docs/b.md"
echo "one" > "$P/repo/log/2026-08.jsonl"
echo "two" > "$P/repo/log/2026-09.jsonl"
echo "deep" > "$P/repo/log/2026/10.jsonl"
echo "hidden" > "$P/repo/log/.hidden.jsonl"
echo "SECRET=1" > "$P/repo/.env"
echo "elsewhere" > "$T/elsewhere.md"
pub() { "$B/publish" "$@" > "$T/out" 2> "$T/err"; echo $?; }
qcount() { ls "$T/state/queue" 2>/dev/null | grep -c '\.json$' | tr -d ' '; }

echo "the scope"
check "$(pub "$P/repo/docs/a.md")" "2" "no scope: refused"
check "$(pub --data --vault "$P/repo/docs/a.md")" "2" "both scopes: refused"
check "$(yes_if -e "$N/share_d/repo")" "no" "…and nothing copied"

echo "one file, both destinations"
check "$(pub --data "$P/repo/docs/a.md")" "0" "exit 0"
check "$(cat "$N/share_d/repo/docs/a.md")" "alpha" "on the NAS at <repo>/<path>"
check "$(cat "$D/share_d/repo/docs/a.md")" "alpha" "in Drive at the same path"
has "$T/out" "published share_d/repo/docs/a.md → nas, drive" "one line per copy"
check "$(ls -A "$D/share_d/repo/docs" | tr '\n' ' ')" "a.md " "no temp file left behind"
check "$(yes_if -e "$N/share_v/repo")" "no" "--data never writes the vault"
check "$(pub --vault "$P/repo/docs/a.md")" "0" "--vault"
check "$(cat "$D/share_v/repo/docs/a.md")" "alpha" "…goes to share_v"
echo "beta" > "$P/repo/docs/a.md"
pub --data "$P/repo/docs/a.md" > /dev/null
check "$(cat "$D/share_d/repo/docs/a.md")" "beta" "a second call rewrites the copy"
(cd "$P/repo" && "$B/publish" --data docs/a.md > /dev/null)
check "$?" "0" "a relative path is relative to the working folder"

echo "worktrees"
check "$(pub --data "$P/repo/.claude/worktrees/topic/docs/b.md")" "0" "a worktree's file"
check "$(cat "$N/share_d/repo/docs/b.md")" "wt" "…goes where the main checkout's would"
echo "main" > "$P/repo/docs/b.md"
check "$(pub --data "$P/repo/docs/b.md" "$P/repo/.claude/worktrees/topic/docs/b.md")" "2" "a worktree copy and the main copy together: refused"
has "$T/err" "name one" "…asking which"
# a repo in a group folder, as studio/pipeline (2026-09-25: its worktree files landed under .claude/worktrees)
mkdir -p "$P/group/repo/.claude/worktrees/topic/scripts" "$P/group/repo/scripts"
echo "nested" > "$P/group/repo/.claude/worktrees/topic/scripts/a.ps1"
echo "plain" > "$P/group/repo/scripts/c.ps1"
echo "stray" > "$P/group/repo/.claude/worktrees/stray"; echo "stray" > "$P/repo/.claude/worktrees/stray"
check "$(pub --data "$P/group/repo/.claude/worktrees/topic/scripts/a.ps1")" "0" "a worktree's file, repo one folder down"
check "$(cat "$D/share_d/group/repo/scripts/a.ps1")" "nested" "…goes where the main checkout's would"
check "$(yes_if -e "$D/share_d/group/repo/.claude")" "no" "…and nothing under .claude/worktrees"
check "$(pub --data --dry-run "$P/group/repo/scripts/c.ps1")" "0" "a plain file in that repo"
has "$T/out" "$D/share_d/group/repo/scripts/c.ps1" "…keeps its path"
pub --data --dry-run "$P/repo/.claude/worktrees/stray" "$P/group/repo/.claude/worktrees/stray" > /dev/null
has "$T/out" "$N/share_d/repo/.claude/worktrees/stray" "a file with no path after the worktree's name: not collapsed"
has "$T/out" "$N/share_d/group/repo/.claude/worktrees/stray" "…at any depth"
echo "main" > "$P/group/repo/scripts/a.ps1"
check "$(pub --data "$P/group/repo/scripts/a.ps1" "$P/group/repo/.claude/worktrees/topic/scripts/a.ps1")" "2" "nested: the worktree copy and the main copy together: refused"

echo "patterns and lists"
check "$(pub --data "$P/repo/log/*.jsonl")" "0" "a quoted pattern"
check "$(grep -c '^published' "$T/out")" "2" "…matches the two files at that level"
check "$(yes_if -e "$D/share_d/repo/log/.hidden.jsonl")" "no" "…and not a hidden file"
check "$(pub --vault "$P/repo/log/**/*.jsonl")" "0" "** crosses folders"
check "$(cat "$N/share_v/repo/log/2026/10.jsonl")" "deep" "…to the file two levels down"
printf '# the logs\n\nlog/2026-0?.jsonl\ndocs/a.md\n' > "$P/repo/publish.list"
(cd "$T" && "$B/publish" --vault --list "$P/repo/publish.list" > "$T/out" 2> "$T/err"); rc=$?
check "$rc" "0" "--list"
check "$(grep -c '^published' "$T/out")" "3" "…lines relative to the list's folder, comments and blanks skipped"
check "$(pub --data "$P/repo/docs/a.md" "$P/repo/nothing-*.md" "$P/repo/missing.md")" "1" "a pattern that matches nothing: exit 1"
has "$T/err" "no match for $P/repo/nothing-*.md" "…named"
has "$T/err" "no such file: $P/repo/missing.md" "a missing file is named too"
has "$T/out" "published share_d/repo/docs/a.md" "…and the rest still goes"
check "$(pub --data --list "$T/no-list.txt")" "2" "a missing list file: refused"

echo "refused before anything is copied"
rm -rf "$N/share_d/repo/log"
check "$(pub --data "$P/repo/log/2026-08.jsonl" "$P/repo/docs")" "2" "a folder"
has "$T/err" "use '$P/repo/docs/**'" "…with the pattern to use"
check "$(yes_if -e "$N/share_d/repo/log/2026-08.jsonl")" "no" "…and the good file was not copied either"
check "$(pub --data "$T/elsewhere.md")" "2" "a file outside the projects folder"
has "$T/err" "not under" "…says why"
check "$(pub --vault "$P/repo/.env")" "2" "an .env file, even to the vault"
check "$(yes_if -e "$N/share_v/repo/.env")" "no" "…never copied"

echo "a destination down: NAS unmounted"
mv "$N/share_d" "$N/offline"
echo "gamma" > "$P/repo/docs/a.md"
check "$(pub --data "$P/repo/docs/a.md" "$P/repo/docs/b.md")" "0" "one destination is enough: exit 0"
has "$T/err" "share_d/repo/docs/a.md → nas queued:" "one line per miss"
has "$T/err" "not mounted" "…saying why"
check "$(grep -c 'nas queued' "$T/err")" "2" "…per file"
has "$T/out" "→ drive" "Drive still took them"
check "$(yes_if -e "$N/share_d")" "no" "the share's root is never created"
check "$(qcount)" "2" "two copies queued"
check "$(pub --data --strict "$P/repo/docs/a.md")" "1" "--strict: both or fail"
check "$(qcount)" "2" "…the same entry, not a second one"
"$B/publish" --status > "$T/st"; rc=$?
check "$rc" "1" "--status exits 1 while something waits"
has "$T/st" "waiting share_d/repo/docs/a.md → nas" "…and names it"
has "$T/st" "MISSING $N/share_d" "…and the missing destination"
check "$(pub --data --delete "$P/repo/docs/b.md")" "0" "--delete with one destination down"
check "$(yes_if -f "$P/repo/docs/b.md")" "yes" "…keeps the file"
has "$T/err" "kept $P/repo/docs/b.md" "…and says so"

echo "retry"
mv "$N/offline" "$N/share_d"
echo "delta" > "$P/repo/docs/a.md"
"$B/publish" --retry > "$T/out" 2> "$T/err"; rc=$?
check "$rc" "0" "--retry exits 0 once all is delivered"
check "$(qcount)" "0" "the queue is empty"
check "$(cat "$N/share_d/repo/docs/a.md")" "delta" "the retry copies the source as it is now"
has "$T/out" "retry: 2 delivered, 0 dropped, 0 still waiting" "a summary line"
check "$("$B/publish" --status > /dev/null; echo $?)" "0" "--status exits 0 with nothing waiting"

echo "every call retries the queue"
mv "$N/share_v" "$N/offline"
pub --vault "$P/repo/docs/a.md" > /dev/null
check "$(qcount)" "1" "queued"
mv "$N/offline" "$N/share_v"
check "$(pub --data "$P/repo/log/2026-08.jsonl")" "0" "an unrelated call"
check "$(qcount)" "0" "…delivered the queued copy first"
has "$T/out" "(queued since" "…and said so"

echo "a queued source that is gone"
mv "$N/share_d" "$N/offline"
echo "tmp" > "$P/repo/docs/gone.md"
pub --data "$P/repo/docs/gone.md" > /dev/null
rm "$P/repo/docs/gone.md"
mv "$N/offline" "$N/share_d"
"$B/publish" --retry > "$T/out" 2> "$T/err"
has "$T/err" "dropped share_d/repo/docs/gone.md → nas" "dropped, with a line"
check "$(qcount)" "0" "…and out of the queue"

echo "a file the job may not rewrite (My Drive's rule; a read-only folder stands in)"
chmod 555 "$D/share_d/repo/docs"
echo "epsilon" > "$P/repo/docs/a.md"
check "$(pub --data "$P/repo/docs/a.md")" "0" "no crash, NAS still took it"
has "$T/err" "Drive refused rewriting repo/docs/a.md" "the line names the file"
check "$(cat "$N/share_d/repo/docs/a.md")" "epsilon" "NAS has the new copy"
chmod 755 "$D/share_d/repo/docs"
"$B/publish" --retry > /dev/null 2>&1

echo "the NAS refuses writes (macOS keeps a launchd job off network volumes)"
chmod 555 "$N/share_v/repo/docs"
echo "zeta" > "$P/repo/docs/z.md"; echo "eta" > "$P/repo/docs/y.md"
check "$(pub --vault "$P/repo/docs/z.md" "$P/repo/docs/y.md")" "0" "Drive still took them"
has "$T/err" "Network Volumes" "the line says which permission"
lacks "$T/err" "rewriting" "…and does not blame a file"
check "$(grep -c 'nas queued' "$T/err")" "2" "…one line per file"
chmod 755 "$N/share_v/repo/docs"
"$B/publish" --retry > /dev/null 2>&1

echo "both down"
mv "$N/share_d" "$N/off1"; mv "$D/share_d" "$D/off2"
check "$(pub --data "$P/repo/docs/a.md")" "1" "no destination took it: exit 1"
check "$(wc -l < "$T/out" | tr -d ' ')" "0" "nothing claimed as published"
mv "$N/off1" "$N/share_d"; mv "$D/off2" "$D/share_d"
"$B/publish" --retry > /dev/null 2>&1

echo "--delete"
echo "bye" > "$P/repo/docs/c.md"
check "$(pub --vault --delete "$P/repo/docs/c.md")" "0" "both took it"
check "$(yes_if -e "$P/repo/docs/c.md")" "no" "…so the local file is gone"
check "$(cat "$N/share_v/repo/docs/c.md")$(cat "$D/share_v/repo/docs/c.md")" "byebye" "…and both copies are there"
has "$T/out" "deleted $P/repo/docs/c.md" "…said"

echo "--dry-run"
check "$(pub --data --dry-run "$P/repo/docs/b.md")" "0" "exit 0"
has "$T/out" "$D/share_d/repo/docs/b.md" "prints the Drive path"
has "$T/out" "$N/share_d/repo/docs/b.md" "…and the NAS path"
echo "changed" > "$P/repo/docs/b.md"
pub --data --dry-run "$P/repo/docs/b.md" > /dev/null
check "$(cat "$N/share_d/repo/docs/b.md")" "main" "…and copies nothing"

echo "--dest: one destination (usage-report's Drive-only copy, 2026-10-19)"
check "$(pub --data --dry-run --dest drive "$P/repo/docs/b.md")" "0" "--dest drive --dry-run"
has "$T/out" "$D/share_d/repo/docs/b.md" "…names the Drive path"
lacks "$T/out" "$N/share_d" "…and not the NAS"
mv "$N/share_d" "$N/offline"
pub --data "$P/repo/docs/b.md" > /dev/null
check "$(qcount)" "1" "the NAS down: its copy queued"
check "$(pub --data --dest drive "$P/repo/docs/b.md")" "0" "the same file, --dest drive"
has "$T/err" "dropped the queued share_d/repo/docs/b.md → nas: --dest drive" "…drops the NAS copy it no longer wants"
check "$(qcount)" "0" "…so nothing waits forever"
has "$T/out" "published share_d/repo/docs/b.md → drive" "…and Drive takes it"
check "$(pub --data --dest drive --strict "$P/repo/docs/b.md")" "0" "--strict means every destination named"
mv "$N/offline" "$N/share_d"
check "$(pub --retry --dest drive)" "2" "--retry takes no --dest"
check "$(pub --data --delete --dest drive "$P/repo/docs/b.md")" "2" "--delete with --dest: refused, a move keeps two copies"
check "$(cat "$P/repo/docs/b.md")" "changed" "…and the source stays"

echo "streaming, an unreadable source, and a destination whose stat never returns (the module, patched)"
"$B/publish" --retry > /dev/null 2>&1
head -c 1000 /dev/urandom > "$P/repo/docs/big.bin"; : > "$P/repo/docs/empty.bin"
echo "hung" > "$P/repo/docs/h1.md"; echo "hung" > "$P/repo/docs/h2.md"; echo "locked" > "$P/repo/docs/locked.md"
cat > "$T/harness.py" <<'PY'
import contextlib, hashlib, importlib.machinery, importlib.util, io, os, pathlib, sys, threading
loader = importlib.machinery.SourceFileLoader("publish", sys.argv[1])
pub = importlib.util.module_from_spec(importlib.util.spec_from_loader("publish", loader))
sys.dont_write_bytecode = True   # no __pycache__ beside the tool (a Linux python writes one there)
loader.exec_module(pub)
P, N, D, Q = (pathlib.Path(os.environ[k]) for k in ("PUBLISH_PROJECTS", "PUBLISH_NAS", "PUBLISH_DRIVE", "PUBLISH_STATE"))
share = pub.SHARES["data"]


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = pub.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def waiting():
    return len(list((Q / "queue").glob("*.json"))) if (Q / "queue").is_dir() else 0


# 1000 bytes in 7-byte chunks: 142 full reads and a short last one, copy and read-back
pub.CHUNK = 7
updates = []


class Sha:
    def __init__(self):
        self.h = hashlib.sha256()

    def update(self, b):
        updates.append(len(b))
        self.h.update(b)

    def digest(self):
        return self.h.digest()


class Hashlib:
    sha256 = Sha
    sha1 = hashlib.sha1


pub.hashlib = Hashlib
rc, out, err = call("--data", str(P / "repo/docs/big.bin"), str(P / "repo/docs/empty.bin"))
pub.hashlib = hashlib
print("chunked rc", rc)
print("chunks", len(updates), max(updates))
for root in (N, D):
    print("chunked same", root.name, sha(root / share / "repo/docs/big.bin") == sha(P / "repo/docs/big.bin"))
    print("empty same", root.name, (root / share / "repo/docs/empty.bin").read_bytes() == b"")
    print("no temp", root.name, not [n for n in os.listdir(root / share / "repo/docs") if n.endswith(".tmp")])

# a read-back that differs is a miss at each destination, queued, and neither counts as down
real_digest = pub.digest
pub.digest = lambda path: (b"x" * 32, 3)
rc, out, err = call("--data", str(P / "repo/docs/big.bin"), str(P / "repo/docs/empty.bin"))
pub.digest = real_digest
print("mismatch rc", rc)
print("mismatch line", "read-back differs from the source (3 of 1000 bytes)" in err, err.count("queued: read-back"))
print("mismatch queued", waiting())
call("--retry")
print("mismatch retried", waiting())

# a source that cannot be read: said at each destination, never queued, no destination down
real_open = open


def locked_open(path, *a, **k):
    if str(path).endswith("locked.md"):
        raise PermissionError(13, "Permission denied", str(path))
    return real_open(path, *a, **k)


pub.open = locked_open
rc, out, err = call("--data", str(P / "repo/docs/locked.md"), str(P / "repo/docs/h1.md"))
del pub.open
print("unreadable rc", rc)
print("unreadable line", err.count("locked.md → nas source unreadable: Permission denied"),
      err.count("locked.md → drive source unreadable: Permission denied"), "queued: source" in err)
print("unreadable queued", waiting(), "published share_d/repo/docs/h1.md → nas, drive" in out)

# a read that fails mid-stream is the source's too: the temp file goes, nothing queued
class Flaky:
    def __init__(self, f):
        self.f = f

    def read(self, n):
        raise OSError(5, "Input/output error")

    def close(self):
        self.f.close()

    def fileno(self):
        return self.f.fileno()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.f.close()


def flaky_open(path, *a, **k):
    f = real_open(path, *a, **k)
    return Flaky(f) if str(path).endswith("locked.md") and "w" not in (a[0] if a else k.get("mode", "r")) else f


pub.open = flaky_open
rc, out, err = call("--data", str(P / "repo/docs/locked.md"))
del pub.open
print("midread rc", rc, err.count("source unreadable: Input/output error"), waiting())
print("midread no temp", not [n for r in (N, D) for n in os.listdir(r / share / "repo/docs") if n.endswith(".tmp")])

# Source descriptor metadata failures belong to the source, before and after streaming.
real_fstat = os.fstat
fstat_source = P / "repo/docs/fstat-fails.md"
fstat_good = P / "repo/docs/fstat-good.md"
bad_rel, good_rel = "repo/docs/fstat-fails.md", "repo/docs/fstat-good.md"
fstat_source.write_text("bad metadata")
bad_identity = fstat_source.stat()
for at in (1, 2):
    for existing in (False, True):
        if existing:
            pub.enqueue("data", "nas", bad_rel, fstat_source, "previous miss")
        entry = pub.qfile("data", "nas", bad_rel)
        before = entry.read_bytes() if entry.exists() else None
        calls = 0

        def failing_fstat(fd):
            global calls
            st = real_fstat(fd)
            if (st.st_dev, st.st_ino) == (bad_identity.st_dev, bad_identity.st_ino):
                calls += 1
                if calls == at:
                    raise OSError(5, "Input/output error")
            return st

        run = pub.Run()
        pub.os.fstat = failing_fstat
        leaked = False
        try:
            result = run.copy("data", fstat_source, bad_rel)
        except OSError:
            leaked, result = True, {}
        finally:
            pub.os.fstat = real_fstat
        after = entry.read_bytes() if entry.exists() else None
        expected = {d: pub.SOURCE + "Input/output error" for d in ("nas", "drive")}
        no_temp = not [n for r in (N, D) for n in os.listdir(r / share / "repo/docs") if n.endswith(".tmp")]
        print("fstat source", at, existing, not leaked, result == expected, before == after,
              waiting() == int(existing), not run.down, no_temp)
        fstat_good.write_text(f"healthy-{at}-{existing}")
        healthy = run.copy("data", fstat_good, good_rel)
        after = entry.read_bytes() if entry.exists() else None
        print("fstat healthy", at, existing, healthy == dict(nas=None, drive=None),
              all((r / share / good_rel).read_bytes() == fstat_good.read_bytes() for r in (N, D)),
              before == after, waiting() == int(existing))
        for rel in (bad_rel, good_rel):
            for dest in ("nas", "drive"):
                pub.dequeue("data", dest, rel)
fstat_source.unlink()
fstat_good.unlink()

# A down NAS must not queue a source that later fails at Drive or at the final identity check.
# Existing retry entries are intentional: retain their exact bytes on a failed fresh copy.
original_put = pub.put
queued_source = P / "repo/docs/queued-locked.md"
queued_rel = "repo/docs/queued-locked.md"


def replace_queued_source():
    replacement = queued_source.with_suffix(".new")
    replacement.write_text("version-two")
    replacement.replace(queued_source)


for failure in ("read", "replace", "final"):
    for existing in (False, True):
        queued_source.write_text("version-one")
        if existing:
            pub.enqueue("data", "nas", queued_rel, queued_source, "previous miss")
        entry = pub.qfile("data", "nas", queued_rel)
        before = entry.read_bytes() if entry.exists() else None

        def fail_after_nas(src, root, rel, dest_name, keep=None):
            if dest_name == "nas":
                if failure == "replace":
                    replace_queued_source()
                raise pub.Miss("NAS is down", down=True)
            copied = original_put(src, root, rel, dest_name, keep)
            if failure == "final":
                replace_queued_source()
            return copied

        pub.put = fail_after_nas
        if failure == "read":
            pub.open = flaky_open
        run = pub.Run()
        result = run.copy("data", queued_source, queued_rel)
        pub.put = original_put
        if failure == "read":
            del pub.open
        after = entry.read_bytes() if entry.exists() else None
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = pub.report("data", queued_rel, result)
        print("failed source queue", failure, existing, before == after, waiting(),
              all(r and r.startswith((pub.SOURCE, pub.CHANGED)) for r in result.values()),
              "queued:" not in err.getvalue(), not got, queued_source.exists())
        # With the source readable again and both destinations up, only an older entry may retry.
        rc, out, err = call("--retry")
        print("failed source retry", failure, existing, rc, waiting(), "published " in out)
queued_source.unlink()

# a share root that vanishes mid-call (unmounted after the first file): seen gone, never made again
pub.CHUNK = 8 << 20
real_put = pub.put
gone = N / share


def put_then_unmount(src, root, rel, dest_name, keep=None):
    copied = real_put(src, root, rel, dest_name, keep)
    if root == gone and gone.is_dir():
        gone.rename(N / "share_d.off")
    return copied


pub.put = put_then_unmount
rc, out, err = call("--data", str(P / "repo/docs/h1.md"), str(P / "repo/docs/h2.md"))
pub.put = real_put
print("vanish", rc, gone.exists(), err.count("h2.md → nas queued:"), "is not there" in err)
(N / "share_d.off").rename(gone)
call("--retry")

# Replacing a source after NAS copied it must not delete the replacement or report two good copies.
source = P / "repo/docs/replaced.md"
source.write_text("version-one")


def replace_after_nas(src, root, rel, dest_name, keep=None):
    copied = real_put(src, root, rel, dest_name, keep)
    if src == source and dest_name == "nas":
        replacement = source.with_suffix(".new")
        replacement.write_text("version-two")
        replacement.replace(source)
    return copied


pub.put = replace_after_nas
rc, out, err = call("--data", "--strict", "--delete", str(source))
pub.put = real_put
print("replaced", rc, source.read_text(), (N / share / "repo/docs/replaced.md").read_text(),
      "source changed" in err, "deleted " in out, waiting())
print("replace-words", "source unreadable" in err, "publish it again" in err,
      "it changed while publishing" in err, "not every destination" in err)

# A change during the second copy, including an in-place rewrite, is detected too.
for replace in (True, False):
    source.write_text("version-one")

    def change_drive(src, root, rel, dest_name, keep=None):
        if src == source and dest_name == "drive":
            if replace:
                replacement = source.with_suffix(".new")
                replacement.write_text("version-two")
                replacement.replace(source)
            else:
                source.write_text("version-two")
        return real_put(src, root, rel, dest_name, keep)

    pub.put = change_drive
    rc, out, err = call("--data", "--strict", "--delete", str(source))
    print("second-copy change", replace, rc, source.read_text(), "source changed" in err)
pub.put = real_put

# A filesystem with coarse timestamps can miss an equal-size rewrite: compare streamed digests too.
source.write_text("version-one")
real_stat_identity = pub.stat_identity
stable = pub.source_identity(source)
pub.stat_identity = lambda st: stable
pub.put = change_drive
rc, out, err = call("--data", "--strict", "--delete", str(source))
pub.put = real_put
pub.stat_identity = real_stat_identity
print("second-copy digest", rc, source.read_text(), "source changed between copies" in err)

# Recheck identity and digest after report, immediately before the source would be deleted.
real_report = pub.report
source.write_text("version-one")


def change_after_report(*args):
    got = real_report(*args)
    replacement = source.with_suffix(".new")
    replacement.write_text("version-two")
    replacement.replace(source)
    return got


pub.report = change_after_report
rc, out, err = call("--data", "--strict", "--delete", str(source))
pub.report = real_report
print("before-delete change", rc, source.read_text(), "kept " in err, "deleted " in out)

source.write_text("version-one")
stable = pub.source_identity(source)
pub.stat_identity = lambda st: stable


def change_bytes_after_report(*args):
    got = real_report(*args)
    source.write_text("version-two")
    return got


pub.report = change_bytes_after_report
rc, out, err = call("--data", "--strict", "--delete", str(source))
pub.report = real_report
pub.stat_identity = real_stat_identity
print("before-delete digest", rc, source.read_text(), "source changed after the copies" in err)
source.unlink()

# the NAS root's stat never returns: Drive still gets both files, the NAS is waited on once
# Leave healthy probes room to answer on a loaded runner too.
pub.PROBE_TIMEOUT = 2.0
hung = N / share
real_is_dir = pathlib.Path.is_dir
never = threading.Event()
waits = []


def is_dir(self):
    if self == hung:
        waits.append(self)
        never.wait()
    return real_is_dir(self)


pathlib.Path.is_dir = is_dir
rc, out, err = call("--data", str(P / "repo/docs/h1.md"), str(P / "repo/docs/h2.md"))
print("hung rc", rc)
print("hung drive", (D / share / "repo/docs/h1.md").read_text().strip(), (D / share / "repo/docs/h2.md").read_text().strip())
print("hung once", len(waits))
print("hung line", err.count("→ nas queued:"), "did not answer in 2 s" in err)
rc, out, err = call("--status")
print("hung status", rc, f"data  nas   DOWN    {hung} did not answer" in out, "data  drive ok" in out, len(waits))

# A verified confidential folder's gate and put share the same timeout, without a Drive API fixture.
gate = pub.Gate.__new__(pub.Gate)
gate.key_of = lambda rel: ("repo", "scope", True)
gate.limited = lambda *args: None
gate.folder = lambda rel: "repo"
hung = D / share
before = len(waits)
pub.PROBED.clear()
run = pub.Run()
run.gates["data"] = gate
result = run.copy("data", P / "repo/docs/h1.md", "repo/docs/h1.md", dests=("drive",))
print("hung gate", "did not answer" in result["drive"], hung in run.down, len(waits) - before)
PY
python3 "$T/harness.py" "$B/publish" > "$T/py" 2>&1
check "$(grep '^chunked rc' "$T/py")" "chunked rc 0" "a chunked copy (7-byte chunks): exit 0"
check "$(grep -c '^chunked same .* True$' "$T/py")" "2" "…the same bytes at both destinations"
check "$(grep '^chunks' "$T/py")" "chunks 572 7" "…in 143 chunks of at most 7 bytes, copy and read-back, per destination"
check "$(grep -c '^empty same .* True$' "$T/py")" "2" "…an empty file too"
check "$(grep -c '^no temp .* True$' "$T/py")" "2" "…and no temp file left"
check "$(grep '^mismatch rc' "$T/py")" "mismatch rc 1" "a read-back that differs: no destination took it"
check "$(grep '^mismatch line' "$T/py")" "mismatch line True 4" "…one line per file and destination, sizes named"
check "$(grep '^mismatch queued' "$T/py") $(grep '^mismatch retried' "$T/py")" "mismatch queued 4 mismatch retried 0" "…queued at both, and the retry delivers"
check "$(grep '^unreadable rc' "$T/py")" "unreadable rc 1" "an unreadable source beside a good one: exit 1, it reached no destination"
check "$(grep '^unreadable line' "$T/py")" "unreadable line 1 1 False" "…named at each destination, not as queued"
check "$(grep '^unreadable queued' "$T/py")" "unreadable queued 0 True" "…nothing queued, and no destination counted down"
check "$(grep '^midread' "$T/py" | tr '\n' ' ')" "midread rc 1 2 0 midread no temp True " "a read that fails mid-copy: the source's fault, no temp file, nothing queued"
for at in 1 2; do
  for existing in False True; do
    check "$(grep "^fstat source $at $existing " "$T/py")" "fstat source $at $existing True True True True True True" "source fstat $at failure (existing queue: $existing): source error, queue unchanged, no root down or temp file"
    check "$(grep "^fstat healthy $at $existing " "$T/py")" "fstat healthy $at $existing True True True True" "…the next healthy file reaches both destinations without changing the queue"
  done
done
for failure in read replace final; do
  check "$(grep "^failed source queue $failure False " "$T/py")" "failed source queue $failure False True 0 True True True True" "NAS down then source $failure failure: no new queue entry or queued report, source retained"
  check "$(grep "^failed source queue $failure True " "$T/py")" "failed source queue $failure True True 1 True True True True" "…a pre-existing NAS entry is preserved without changing its contents"
  check "$(grep "^failed source retry $failure False " "$T/py")" "failed source retry $failure False 0 0 False" "…retry has no new source path to publish"
  check "$(grep "^failed source retry $failure True " "$T/py")" "failed source retry $failure True 0 0 True" "…an older entry still retries intentionally once the source is readable"
done
check "$(grep '^hung rc' "$T/py")" "hung rc 0" "the NAS stat never returns: exit 0"
check "$(grep '^hung drive' "$T/py")" "hung drive hung hung" "…Drive still took both files"
check "$(grep '^vanish' "$T/py")" "vanish 0 False 1 True" "a share root unmounted after the first file: the next queued, the root never made again"
check "$(grep '^replaced ' "$T/py")" "replaced 1 version-two version-one True False 0" "replacement between copies: fail, retain the new source, never queue or delete it"
check "$(grep '^replace-words ' "$T/py")" "replace-words False True True False" "…said as a changed source to publish again, never unreadable, never a destination short"
check "$(grep '^second-copy change True' "$T/py")" "second-copy change True 1 version-two True" "replacement inside the second copy is detected by identity"
check "$(grep '^second-copy change False' "$T/py")" "second-copy change False 1 version-two True" "an in-place source rewrite between copies also fails and retains it"
check "$(grep '^second-copy digest ' "$T/py")" "second-copy digest 1 version-two True" "equal metadata cannot excuse different streamed source digests"
check "$(grep '^before-delete change ' "$T/py")" "before-delete change 1 version-two True False" "replacement before deletion: recheck the source and retain it"
check "$(grep '^before-delete digest ' "$T/py")" "before-delete digest 1 version-two True" "rehash before deletion even when file identity and timestamps match"
check "$(grep '^hung once' "$T/py")" "hung once 1" "…after one wait, not one per file"
check "$(grep '^hung line' "$T/py")" "hung line 2 True" "…each NAS copy queued, saying why"
check "$(grep '^hung status' "$T/py")" "hung status 1 True True 2" "--status names the hung root DOWN, the other ok, in one more wait"
check "$(grep '^hung gate' "$T/py")" "hung gate True True 1" "a confidential folder's gate and put share one wait and queue the down root"
grep -q Traceback "$T/py" && { echo "  FAIL the harness raised:"; cat "$T/py"; fails=$((fails+1)); }
"$B/publish" --retry > /dev/null 2>&1
check "$(qcount)" "0" "…and the retry delivers them once it answers"
for v in soon inf nan -1 0; do
  check "$(PUBLISH_PROBE_TIMEOUT=$v "$B/publish" --status 2>&1; echo "rc=$?")" "$("$B/publish" --status 2>&1; echo "rc=$?")" "PUBLISH_PROBE_TIMEOUT=$v: the default, no crash, no root down"
done
rm -f "$P/repo/docs/big.bin" "$P/repo/docs/empty.bin" "$P/repo/docs/h1.md" "$P/repo/docs/h2.md" "$P/repo/docs/locked.md"

echo "never lists a destination"
lacks "$B/publish" "listdir" "no os.listdir"
lacks "$B/publish" "iterdir" "no iterdir"
check "$(grep 'glob(' "$B/publish" | grep -vcE 'glob\.glob\(pat,|QUEUE\.glob\(' | tr -d ' ')" "0" "globbing only on sources and the local queue"

echo "the destinations from the config dir: a value, and a link to a folder with a space in its path"
mkdir -p "$T/a nas/share_d" "$T/a share root/share_d"
echo "$T/a nas" > "$(cfg_own lighthouse/nas)"; ln -s "$T/a share root" "$(cfg_own lighthouse/drive)"
env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data "$P/repo/docs/a.md" > /dev/null 2>&1
check "$(cat "$T/a nas/share_d/repo/docs/a.md" "$T/a share root/share_d/repo/docs/a.md" 2>&1 | tr '\n' ' ')" "$(cat "$P/repo/docs/a.md") $(cat "$P/repo/docs/a.md") " "both reached through the keys"

echo "a destination symlink to a path-value file"
rm "$(cfg_own lighthouse/nas)"
echo "$T/a nas" > "$T/nas-path"
ln -s "../../nas-path" "$(cfg_own lighthouse/nas)"
env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data --strict "$P/repo/docs/b.md" > "$T/out" 2> "$T/err"
check "$?" "0" "a linked path-value file and a linked folder both work"
check "$(cat "$T/a nas/share_d/repo/docs/b.md")" "$(cat "$P/repo/docs/b.md")" "the file-valued NAS link uses the file's value"
check "$(cat "$T/a share root/share_d/repo/docs/b.md")" "$(cat "$P/repo/docs/b.md")" "the folder-valued Drive link uses the folder"

echo "a configured link into a hung mount: startup reaches the bounded probe"
rm "$(cfg_own lighthouse/nas)"
ln -s "../../a nas" "$(cfg_own lighthouse/nas)"
cat > "$T/linked.py" <<'PY'
import os, pathlib, runpy, sys, threading
key = pathlib.Path(os.environ["REGATTA_CONFIG"]) / "lighthouse/nas"
hung = pathlib.Path(os.environ["PUBLISH_LINK_HUNG"])
real_is_dir, real_resolve = pathlib.Path.is_dir, pathlib.Path.resolve
never = threading.Event()


def is_dir(self):
    if self == hung:
        print("probe", self, flush=True)
        never.wait()
    return real_is_dir(self)


def resolve(self, *args, **kwargs):
    if self == key:
        raise AssertionError("a destination link must not be resolved before its bounded probe")
    return real_resolve(self, *args, **kwargs)


pathlib.Path.is_dir, pathlib.Path.resolve = is_dir, resolve
tool = sys.argv.pop(1)
runpy.run_path(tool, run_name="__main__")
PY
cat > "$T/linked-run.py" <<'PY'
import os, subprocess, sys
# This bound covers the healthy Drive lookups as well as the hung NAS probe.
env = dict(os.environ, PUBLISH_PROBE_TIMEOUT="2")
env.pop("PUBLISH_NAS", None)
env.pop("PUBLISH_DRIVE", None)
try:
    p = subprocess.run([sys.executable, *sys.argv[1:]], env=env, capture_output=True, text=True, timeout=15)
except subprocess.TimeoutExpired:
    print("FAIL startup or exit waited on the hung mount")
    sys.exit(1)
print(p.stdout, end="")
print(p.stderr, end="")
print("rc", p.returncode)
PY
# Keep the relative link's spelling: resolving it, including its target, would make the same unbounded stat.
PUBLISH_LINK_HUNG="$(cfg_own lighthouse)/../../a nas/share_d" python3 "$T/linked-run.py" "$T/linked.py" "$B/publish" --data "$P/repo/docs/a.md" "$P/repo/docs/b.md" > "$T/linked" 2>&1
check "$?" "0" "the command and its daemon exit within the outer bound"
has "$T/linked" "rc 0" "the healthy Drive destination still takes both files"
check "$(grep -c '^probe ' "$T/linked")" "1" "the linked NAS is probed only once for both files"
has "$T/linked" "did not answer in 2 s" "the root timeout queues the NAS copies"
has "$T/linked" "published share_d/repo/docs/b.md → drive" "the next file reaches Drive too"
PUBLISH_LINK_HUNG="$(cfg_own lighthouse)/../../a nas/share_d" python3 "$T/linked-run.py" "$T/linked.py" "$B/publish" --status > "$T/linked" 2>&1
check "$?" "0" "status and its daemon exit within the outer bound"
has "$T/linked" "data  nas   DOWN" "status names the linked hung root DOWN"
has "$T/linked" "data  drive ok" "status still reports Drive"
env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --retry > /dev/null 2>&1
check "$(qcount)" "0" "the linked copies deliver once the root answers"
check "$(cat "$T/a nas/share_d/repo/docs/b.md")" "$(cat "$P/repo/docs/b.md")" "the retry uses the configured linked NAS"
# Target classification itself can stall before a share probe; it is bounded and not retried.
PUBLISH_LINK_HUNG="$(cfg_own lighthouse)/../../a nas" python3 "$T/linked-run.py" "$T/linked.py" "$B/publish" --data "$P/repo/docs/a.md" "$P/repo/docs/b.md" > "$T/linked" 2>&1
check "$?" "0" "a hung link-target inspection exits within the outer bound"
has "$T/linked" "rc 0" "the other destination still takes both files when target inspection stalls"
check "$(grep -c '^probe ' "$T/linked")" "1" "an unanswered configuration inspection is waited on only once"
has "$T/linked" "did not answer in 2 s" "the configuration timeout is reported as down"
env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --retry > /dev/null 2>&1
rm "$(cfg_own lighthouse/nas)" "$(cfg_own lighthouse/drive)"

echo "one destination configured: --delete and --strict refused, a queued copy to the other kept (B9 review)"
mkdir -p "$T/one nas/share_d"; echo "$T/one nas" > "$(cfg_own lighthouse/nas)"
check "$(env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data --delete "$P/repo/docs/a.md" > /dev/null 2>&1; echo "rc=$? $(yes_if -f "$P/repo/docs/a.md")")" "rc=2 yes" "--delete with only lighthouse/nas: exit 2, the source stays"
check "$(env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data --strict "$P/repo/docs/a.md" > /dev/null 2>&1; echo "rc=$?")" "rc=2" "--strict with only lighthouse/nas: exit 2"
mkdir -p "$T/state/queue"; printf '{"scope":"data","dest":"drive","rel":"repo/docs/a.md","source":"%s","since":"x","tries":1,"reason":"x"}' "$P/repo/docs/a.md" > "$T/state/queue/stale.json"
check "$(env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --retry 2>&1 >/dev/null; echo "rc=$?")" "publish: left share_d/repo/docs/a.md → drive queued: lighthouse/drive is not configured
rc=1" "a queued copy to an unconfigured destination: one line, no KeyError, kept"
check "$(qcount)" "1" "…still queued"
rm -f "$T/state/queue/stale.json"
echo "a Drive link that dangles (Drive not running): still a destination, its copy queued, the source kept"
ln -s "$T/no drive" "$(cfg_own lighthouse/drive)"
check "$(env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data --delete "$P/repo/docs/a.md" > /dev/null 2>&1; echo "$(qcount) $(yes_if -f "$P/repo/docs/a.md")")" "1 yes" "the Drive copy queued, the file not deleted"
rm -rf "$T/state/queue" "$(cfg_own lighthouse/nas)" "$(cfg_own lighthouse/drive)"

echo "no destination configured: refused"
check "$(env -u PUBLISH_NAS -u PUBLISH_DRIVE "$B/publish" --data "$P/repo/docs/a.md" 2>&1 >/dev/null; echo "rc=$?")" "publish: no destination — set lighthouse/nas or lighthouse/drive in the regatta config dir
rc=2" "neither key nor variable: exit 2, saying which keys"

echo
if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi
