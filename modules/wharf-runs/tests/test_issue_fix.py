#!/usr/bin/env python3
"""The issue loop's S6 in wharf-runs (docs/issue-loop-2026-11-21.md R7, R16): a fix branch's landing slice under its
scope's ops_mode (bin/autofinish's ops_mode, held_slice, handed_held), and the run record's reason (bin/runwhy.py).

A scratch repo with an origin, one worktree per case on a `claude/h/<date>-<topic>` branch, and a registry of the
suite's own (CLAUDE_REPOS_JSON); nothing outside the temp root is read or written. Run by test_autofinish.sh, whose
HOME and REGATTA_CONFIG it keeps; alone: python3 modules/wharf-runs/tests/test_issue_fix.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

B = Path(__file__).resolve().parent.parent / "bin"
fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   " + label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def starts(got, prefix, label):
    check(str(got)[:len(prefix)] if got else got, prefix, label)


def load(name, path):
    loader = SourceFileLoader(name, str(path))
    mod = module_from_spec(spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


T = Path(tempfile.mkdtemp()).resolve()
try:
    def git(cwd, *a):
        return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout.strip()

    mail = "test" + "@" + "example.invalid"   # built, so the publish gate's address scan reads no fixture address
    ident = ["-c", "user.name=Test", "-c", "user.email=" + mail, "-c", "init.defaultBranch=main"]
    origin, repo = T / "origin.git", T / "fx"
    subprocess.run(["git", *ident, "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", *ident, "init", "-q", str(repo)], check=True)
    for k, v in (("user.name", "Test"), ("user.email", mail), ("commit.gpgsign", "false")):
        git(repo, "config", k, v)

    def write(root, rel, text):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    write(repo, ".claude/workflow.json", json.dumps({"autofinish": "all", "autofinish_exclude": ["modules/gated/"]}))
    write(repo, ".helloworld/allowlist.txt", "pub/p.md\n")
    for rel in ("docs/a.md", "modules/gated/g.py", "src/x.py", "data/d.json", "pub/p.md"):
        write(repo, rel, "one\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    git(repo, "branch", "-M", "main")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "-u", "origin", "main")

    def branch(topic):
        return "claude/h/2026-11-28-" + topic

    def wt(topic, change, subject="work: "):
        """A worktree on `topic`'s branch, CHANGE(path) applied and committed (SUBJECT, then the topic)."""
        w = repo / ".claude" / "worktrees" / topic
        git(repo, "worktree", "add", "-q", str(w), "-b", branch(topic), "main")
        change(w)
        git(w, "add", "-A")
        git(w, "commit", "-qm", subject + topic)
        return w

    def add_line(rel, text="two\n"):
        return lambda w: (w / rel).open("a").write(text)

    REG = T / "reg.json"
    os.environ["CLAUDE_REPOS_JSON"] = str(REG)

    def reg(**scopes):
        REG.write_text(json.dumps({"repos": {}, "scopes": scopes}))

    af = load("autofinish_fix", B / "autofinish")
    R, MAIN = str(repo), "main"

    print("ops_mode: the mode a fix branch lands under, dnd unless every scope that sets it says yolo")
    reg(work={"repos": [R]})
    check(af.ops_mode(R), ("dnd", "no scope of the repo sets ops_mode"), "a missing key reads dnd")
    reg(work={"repos": [R], "ops_mode": "yolo"})
    check(af.ops_mode(R)[0], "yolo", "a scope listing the repo with ops_mode yolo: yolo")
    reg(work={"repos": [R], "ops_mode": "dnd"})
    check(af.ops_mode(R)[0], "dnd", "  with ops_mode dnd: dnd")
    reg(work={"repos": [R], "ops_mode": "max"})
    check(af.ops_mode(R), ("dnd", "scope work's ops_mode is 'max', neither dnd nor yolo"), "a value that does not read: dnd")
    reg(all={"repos": ["*"], "ops_mode": "dnd"}, work={"repos": [R], "ops_mode": "yolo"})
    check(af.ops_mode(R), ("dnd", "scope all's ops_mode"), "an umbrella listed first that says dnd is not hidden by the repo's yolo")
    reg(all={"repos": ["*"]}, work={"repos": [R], "ops_mode": "yolo"})
    check(af.ops_mode(R), ("dnd", "scope all sets no ops_mode"), "  an umbrella without the key votes dnd: an absent key is dnd")
    reg(all={"repos": ["*"], "ops_mode": "yolo"}, work={"repos": [R], "confidential": True})
    check(af.ops_mode(R), ("dnd", "scope work sets no ops_mode"),
          "  an umbrella's yolo never widens a scope of the repo that set no key (round 2's review)")
    reg(other={"repos": ["/elsewhere/repo"], "ops_mode": "yolo"})
    check(af.ops_mode(R)[0], "dnd", "a yolo scope that does not list the repo is no vote")
    REG.write_text('{"scopes": {"work": {"repos": ["' + R + '"], "ops_mode": "yolo"}')
    check(af.ops_mode(R), ("dnd", "the registry does not read"), "a torn registry: dnd")
    REG.write_text(json.dumps({"scopes": {"sec": {"repos": R, "confidential": True, "ops_mode": "yolo"}}}))
    check(af.ops_mode(R)[0], "dnd", "a confidential scope whose repos is no list: dnd")
    os.environ["CLAUDE_REPOS_JSON"] = str(T / "absent.json")
    check(af.ops_mode(R)[0], "dnd", "no registry at all: dnd")
    os.environ["CLAUDE_REPOS_JSON"] = str(REG)

    print("fix_branch: the topic is the marker")
    check([af.fix_branch(b) for b in (branch("bl-bug-12-x"), branch("bug-12"), "claude/h/bl-bug-12", "", None,
                                       "main", "claude/h/2026-11-28-x-bl-bug-1")],
          [True, False, False, False, False, False, False], "only a claude/* branch whose topic begins bl-bug-")

    print("handed_held: a fix branch is judged by held_slice under ops_mode, at the start and at pr's re-judge")
    pub_fix = wt("bl-bug-1-pub", add_line("pub/p.md"))
    pub_plain = wt("plain-pub", add_line("pub/p.md"))
    reg(work={"repos": [R]})
    starts(af.handed_held(R, str(pub_fix), MAIN), "a public publish (pub/p.md goes to the public twin) — a fix branch, under ops_mode dnd",
           "a curated fix branch (no brief on it) with no ops_mode key holds a published path, as dnd")
    check(af.handed_held(R, str(pub_plain), MAIN), None, "  the same change on a plain branch lands, as a typed /finish does (D1-C)")
    check(af.handed_held(R, str(pub_plain), MAIN, branch=branch("bl-bug-9-pub")) is not None, True,
          "  the branch given (autofinish-run's t.branch) is the marker too")
    reg(work={"repos": [R], "ops_mode": "yolo"})
    check(af.handed_held(R, str(pub_fix), MAIN), None, "under ops_mode yolo the published path lands")
    REG.write_text("{not json")
    starts(af.handed_held(R, str(pub_fix), MAIN), "a public publish", "a registry that does not read holds it as dnd")

    reg(work={"repos": [R], "ops_mode": "yolo"})
    gated = wt("bl-bug-2-gated", add_line("modules/gated/g.py"))
    check(af.handed_held(R, str(gated), MAIN), None, "an autofinish_exclude path lands under yolo (the owner, 2026-12-05)")
    inplace_cfg = ("all", [], None, ["modules/gated/", "memory/"])
    mem = wt("bl-bug-3-mem", lambda w: write(w, "memory/m.md", "x\n"))
    check(af.handed_held(R, str(mem), MAIN, cfg=inplace_cfg), None, "  and an in_place path")

    code_cap = int(af.FIX_MAX_INSERTED * af.size_split.CODE_RATIO)
    test_cap = int(af.FIX_MAX_INSERTED * af.size_split.TEST_RATIO)
    check((code_cap, test_cap), (450, 1200), "the size cap is 450 code and 1200 test inserted lines")
    check(tuple(af.size_split.scaled_caps(af.FIX_RIDER)), (150, 400), "  and a fixed rider adds 150 and 400, never a whole cap")
    rider = int(af.FIX_RIDER * af.size_split.CODE_RATIO)   # what one fixed rider adds to the code cap
    big = wt("bl-bug-4-big", lambda w: (add_line("src/x.py", "y\n" * code_cap)(w),
                                       write(w, "tests/test_x.py", "y\n" * test_cap)))
    check(af.handed_held(R, str(big), MAIN), None,
          "the size cap: %d code + %d test inserted lines land under yolo" % (code_cap, test_cap))
    mix_ok = wt("bl-bug-4-mix", lambda w: (add_line("src/x.py", "y\n" * 140)(w),
                                           write(w, "tests/test_mix.py", "y\n" * 390)))
    check(af.handed_held(R, str(mix_ok), MAIN), None,
          "  140 code + 390 test inserted lines land under yolo")
    over = wt("bl-bug-5-over", add_line("src/x.py", "y\n" * (code_cap + 1)))
    starts(af.handed_held(R, str(over), MAIN), "a fix over the size cap (%d inserted code lines, the cap %d)" % (code_cap + 1, code_cap),
           "  one more code line holds, in yolo")
    over_test = wt("bl-bug-5-test", lambda w: write(w, "tests/test_big.py", "y\n" * (test_cap + 1)))
    starts(af.handed_held(R, str(over_test), MAIN), "a fix over the size cap (%d inserted test lines, the cap %d)" % (test_cap + 1, test_cap),
           "  one more test line holds too")
    doc_code = wt("bl-bug-5-doc", lambda w: (add_line("src/x.py", "y\n" * (code_cap - 10))(w),
                                             write(w, "docs/tests-guide.md", "y\n" * 11)))
    starts(af.handed_held(R, str(doc_code), MAIN), "a fix over the size cap (%d inserted code lines, the cap %d)" % (code_cap + 1, code_cap),
           "  docs/tests-guide.md counts as code against the size cap")
    reg(work={"repos": [R], "ops_mode": "dnd"})
    starts(af.handed_held(R, str(over), MAIN), "a fix over the size cap", "  and in dnd")
    over_plain = wt("plain-over", add_line("src/x.py", "y\n" * (code_cap + 1)))
    check(af.handed_held(R, str(over_plain), MAIN), None, "  a plain branch has no size cap")

    print("the size cap grows by a rider's share for each rider the fix names fixed (the issue loop's S23)")
    reg(work={"repos": [R], "ops_mode": "yolo"})

    # claim-lines-edges: the riders the cap counts are those the starter's marker on the lead lists (GitHub, every
    # host's record), read through the core's api, here a stand-in: MARKERS[lead n] = (seed branch, [(ref, n, key)], login)
    # EDITED: leads whose starter's marker was PATCHed since its post (its `updated_at` other than its `created_at`)
    MARKERS, API, LATER, EDITED = {}, {"calls": 0, "down": False, "fail": 0}, {}, set()
    BOT = "machine-acct"

    def api(method, path, body=None, tok=None, timeout=15, _plain=False):
        API["calls"] += 1
        import re as _re
        m = _re.fullmatch(r"/repos/example/logbook/issues/(\d+)/comments\?per_page=100&page=(\d+)", path)
        if method != "GET" or not m or API["down"]:
            return 0, None
        if API["fail"]:   # a read that fails this many times, then answers
            API["fail"] -= 1
            return 502, None
        mk = MARKERS.get(int(m.group(1)))
        if not mk or m.group(2) != "1":
            return 200, []

        def body(mk, edited=False):
            lines = "\n".join("Rider: %s#%d%s" % (r, n, " [%s]" % k if k else "") for r, n, k in mk[1])
            return {"user": {"login": mk[2]}, "body": "Riders.\n\n<!-- helm-riders: %s -->\n%s" % (mk[0], lines),
                    "created_at": "2026-11-28T10:00:00Z", "updated_at": "2026-11-28T1%d:00:00Z" % (1 if edited else 0)}
        # LATER[lead n]: newer markers posted after the starter's, oldest first (as a build on the machine account could)
        return 200, [{"user": {"login": "someone"}, "body": "a comment"}, body(mk, int(m.group(1)) in EDITED)] + [
            body(x) for x in LATER.get(int(m.group(1)), [])]

    def riders(topic, lines, *names, carried=None, key=True, curate=False, ref="example/logbook", keyform=False,
               who=BOT, marked=None, test_lines=0):
        """A fix of LINES inserted lines whose commit message names NAMES on `Covers:` lines, the starter's marker on its
        lead listing CARRIED (NAMES by default; () none) of the logbook, by WHO for seed branch MARKED (its own by
        default), the seed brief beside it; with CURATE, squashed as /finish curates it, the brief kept on `-raw`."""
        carried = names if carried is None else carried
        tag = (lambda n: " [k%d]" % n) if key else (lambda n: "")
        brief = "docs/handoff/2026-11-28-%s.md" % topic
        lead = int(topic.split("-")[2]) if topic.startswith("bl-bug-") else None
        if lead is not None and carried != ():
            MARKERS[lead] = (marked or branch(topic), [("example/logbook", n, "k%d" % n if key else None) for n in carried], who)
        w = wt(topic, lambda w: write(w, brief, "Task: Fix example/logbook#1\n" + "".join(
            "Rider: %s#%d%s\n" % (ref, n, tag(n)) for n in carried)) if carried != () else write(w, "docs/a.md", "seed\n"),
               subject="Seed: ")
        (w / "src/x.py").open("a").write("y\n" * lines)
        if test_lines:
            write(w, "tests/test_r.py", "y\n" * test_lines)
            git(w, "add", "-A")
        git(w, "commit", "-qam", "fix: the parser\n\n" + "".join("Covers: %s#%d%s\n" % (ref, n, tag(n)) for n in names))
        if curate:
            git(w, "branch", "-f", branch(topic) + "-raw", "HEAD")
            git(w, "reset", "-q", "--soft", "main")
            git(w, "rm", "-q", "--cached", brief)
            (w / brief).unlink()
            git(w, "commit", "-qm", "fix: the parser, curated\n\n" + "".join(
                ("Covers: issue [k%d]\n" % n) if keyform else ("Covers: %s#%d%s\n" % (ref, n, tag(n))) for n in names))
        return w

    def capped(w, cap, label, kind="code"):
        """The size cap holds fix W at CAP (the seed brief's own lines count too, as on an uncurated branch)."""
        got = af.handed_held(R, str(w), MAIN) or ""
        check((got.startswith("a fix over the size cap ("), "inserted %s lines, the cap %s" % (kind, cap) in got), (True, True), label)

    real_max, real_log, real_api, real_trusted = af.fix_group_max, af.fix_logbook, af.common.api, af.fix_trusted
    real_retry, af.FIX_MARKER_RETRY = af.FIX_MARKER_RETRY, 0
    af.fix_logbook = lambda: "example/logbook"
    af.common.api, af.fix_trusted = api, (lambda ol: (BOT, "owner-acct"))
    try:
        one = riders("bl-bug-20-one", code_cap + 50, 21)
        check(af.handed_held(R, str(one), MAIN), None, "a fix naming one fixed rider the starter's marker lists lands past the lead's cap")
        rider_mix = riders("bl-bug-71-mix", 585, 72, test_lines=1590)
        check(af.handed_held(R, str(rider_mix), MAIN), None,
              "  1 fixed rider grows both caps to 600 code and 1600 test (590 code + 1590 test pass)")
        own = riders("bl-bug-22-own", code_cap + 50, 22)
        capped(own, "%d)" % code_cap, "  its own bug's Covers line grows nothing")
        twice = riders("bl-bug-23-twice", 2 * code_cap + 50, 24)
        capped(twice, "%d: %d and %d more for each of 1 fixed riders)" % (code_cap + rider, code_cap, rider),
               "  one rider grows it by a rider's share, no more")
        for label, w in (("no marker at all", riders("bl-bug-41-nobrief", code_cap + 50, 42, carried=())),
                         ("a ref the marker never listed", riders("bl-bug-43-other", code_cap + 50, 44, carried=(45,))),
                         ("a ref off the logbook", riders("bl-bug-46-elsewhere", code_cap + 50, 47, ref="any/repo")),
                         ("a stranger's marker", riders("bl-bug-66-stranger", code_cap + 50, 67, who="someone")),
                         ("another seed branch's marker",
                          riders("bl-bug-68-otherseed", code_cap + 50, 69, marked=branch("bl-bug-68-earlier")))):
            capped(w, "%d)" % code_cap, "  a Covers line grows nothing for %s" % label)
        keyless = riders("bl-bug-48-keyless", code_cap + 50, 49, key=False)
        check(af.handed_held(R, str(keyless), MAIN), None, "a keyless rider's `Covers:` line, the Rider line's text, counts")
        curated = riders("bl-bug-50-curated", code_cap + 50, 51, curate=True)
        check(af.handed_held(R, str(curated), MAIN), None, "a curated fix: its ref-form claim counts through the marker")
        kf = riders("bl-bug-52-keyform", code_cap + 50, 53, curate=True, keyform=True)
        check(af.handed_held(R, str(kf), MAIN), None,
              "  a curated commit's key-form `Covers: issue [<key>]` counts through the marker's Rider line of that key")
        rp = riders("bl-bug-63-reprep", code_cap + 50, 64, curate=True, keyform=True)
        git(rp, "branch", "-f", branch("bl-bug-63-reprep") + "-raw", "HEAD")   # a re-preparation: -raw holds no seed add
        check(af.handed_held(R, str(rp), MAIN), None,
              "claim-lines-edges: a re-prepared fix (no seed add on -raw or the tip) still counts its marker's riders")
        git(rp, "branch", "-D", branch("bl-bug-63-reprep") + "-raw")
        check(af.handed_held(R, str(rp), MAIN), None, "  as does a landing host with no -raw at all")
        rb = riders("bl-bug-60-restore", code_cap + 50, 61, carried=(62,), curate=True, keyform=True)
        git(rb, "branch", "-f", branch("bl-bug-60-restore") + "-raw", "HEAD")
        for rel, subject in (("docs/handoff/2026-11-28-bl-bug-60-restore.md", "Docs: restore the dispatch brief for a stopped build"),
                             ("docs/handoff/2026-11-30-bl-bug-60-restore.md", "Seed: the next stage of bl-bug-60-restore (pickup next)")):
            write(rb, rel, "Task: Fix example/logbook#1\nRider: example/logbook#61 [k61]\n")
            git(rb, "add", "-A")
            git(rb, "commit", "-qm", subject)
        git(rb, "branch", "-f", branch("bl-bug-60-restore") + "-raw", "HEAD")
        capped(rb, "%d)" % code_cap,
               "  a brief a builder restored, or pickup next's untrailered Seed:, adds a Rider line that grows nothing")
        unk = riders("bl-bug-54-keyunknown", code_cap + 50, 55, carried=(56,), curate=True, keyform=True)
        capped(unk, "%d)" % code_cap, "  a key no Rider line of the marker names grows nothing")
        API["down"] = True
        capped(one, "%d)" % code_cap, "  the marker unread (offline, no token): it grows nothing")
        check("its lead's riders marker did not read" in (af.handed_held(R, str(one), MAIN) or ""), True,
              "  …and the hold says the marker did not read, apart from a fix with no riders")
        API["down"] = False
        API["fail"] = 1
        check(af.handed_held(R, str(one), MAIN), None, "round desk1: a marker read that fails once and answers on the retry counts")
        API["fail"] = 2
        capped(one, "%d)" % code_cap, "  one that fails twice grows nothing")
        API["fail"] = 0
        nm = riders("bl-bug-72-newer", 2 * code_cap + 50, 73, 74, carried=(73,))
        LATER[72] = [(branch("bl-bug-72-newer"), [("example/logbook", n, "k%d" % n) for n in (73, 74, 75)], BOT)]
        capped(nm, "%d: %d and %d more for each of 1 fixed riders)" % (code_cap + rider, code_cap, rider),
               "round desk1: a newer trusted marker listing more riders does not grow the cap (the oldest counts)")
        ed = riders("bl-bug-76-edited", code_cap + 50, 77)
        check(af.handed_held(R, str(ed), MAIN), None, "  the starter's marker as posted counts (its control)")
        EDITED.add(76)
        LATER[76] = [(branch("bl-bug-76-edited"), [("example/logbook", 77, "k77")], BOT)]
        capped(ed, "%d)" % code_cap,
               "round desk2: an edited oldest marker grows nothing, and a later one does not stand in for it")
        af.fix_trusted = lambda ol: ()
        capped(one, "%d)" % code_cap, "  no trusted login reads: it grows nothing")
        af.fix_trusted = lambda ol: (BOT, "owner-acct")
        n0 = API["calls"]
        nocov = riders("bl-bug-70-nocovers", code_cap + 50)
        capped(nocov, "%d)" % code_cap, "  a fix naming no Covers line is capped")
        check(API["calls"], n0, "  …and asks GitHub nothing")
        af.fix_logbook = lambda: None
        starts(af.handed_held(R, str(one), MAIN), "a fix over the size cap", "  the logbook key unread: it grows nothing")
        af.fix_logbook = lambda: "example/logbook"
        many = riders("bl-bug-25-many", 3 * code_cap, *range(26, 36))
        af.fix_group_max = lambda: 2
        capped(many, "%d:" % (code_cap + 2 * rider), "  at most helm/bug-group-max riders count")
        af.fix_group_max = lambda: 0
        starts(af.handed_held(R, str(one), MAIN), "a fix over the size cap", "  a cap of 0 (or one unread) grows nothing")
        af.fix_group_max = real_max
        check(isinstance(real_max(), int), True, "fix_group_max reads through lighthouse's one reader, a whole number")
        check(af.handed_held(R, str(riders("plain-riders", 3 * code_cap, 40)), MAIN), None,
              "  a plain branch has no size cap still")
        REG.write_text(json.dumps({"repos": {}, "scopes": {"work": {"repos": [R], "ops_mode": "yolo"}}, "machine_account": BOT}))
        check(BOT in real_trusted(af.fix_ops_land()), True, "fix_trusted: the registry's machine account")
        REG.write_text('{"repos": ')
        check(real_trusted(af.fix_ops_land()), (), "  a torn registry trusts nobody")
    finally:
        af.fix_group_max, af.fix_logbook, af.common.api, af.fix_trusted = real_max, real_log, real_api, real_trusted
        af.FIX_MARKER_RETRY = real_retry

    reg(work={"repos": [R], "ops_mode": "yolo"})
    link = wt("bl-bug-6-link", lambda w: os.symlink("../modules/gated/g.py", str(w / "src/l.py")))
    starts(af.handed_held(R, str(link), MAIN), "a fix's symlink (src/l.py)", "a symlink into a gated path, under yolo, holds")
    check(af.handed_held(R, str(wt("plain-link", lambda w: os.symlink("x.py", str(w / "src/l2.py")))), MAIN), None,
          "  a plain branch's link lands, as a typed /finish does")

    out_of_gate = wt("bl-bug-7-mv-out", lambda w: git(w, "mv", "modules/gated/g.py", "src/g.py"))
    check(af.handed_held(R, str(out_of_gate), MAIN), None, "a rename out of a gated path lands")
    into_gate = wt("bl-bug-8-mv-in", lambda w: git(w, "mv", "src/x.py", "modules/gated/x.py"))
    check(af.handed_held(R, str(into_gate), MAIN), None, "  and a rename into one")

    reg(work={"repos": [R], "ops_mode": "dnd"})
    data = wt("bl-bug-10-data", lambda w: (w / "data/d.json").unlink())
    starts(af.handed_held(R, str(data), MAIN), "a deletion of data (data/d.json)", "dnd holds a deletion of data")
    money = wt("bl-bug-11-money", add_line("docs/a.md", "It costs $40 a month.\n"))
    starts(af.handed_held(R, str(money), MAIN), "money in the diff (docs/a.md", "  and money in the prose")
    reg(work={"repos": [R], "ops_mode": "yolo"})
    check(af.handed_held(R, str(money), MAIN), None, "  yolo lands them")

    print("held_slice: a fix branch under a mode launch is judged by the lower of the mode and ops_mode")
    reg(work={"repos": [R], "ops_mode": "dnd"})
    starts(af.held_slice(R, str(pub_fix), MAIN, "yolo"), "a public publish", "a fix branch's yolo launch under ops_mode dnd holds as dnd")
    check(af.held_slice(R, str(pub_plain), MAIN, "yolo"), None, "  a plain branch's yolo launch lands it")
    starts(af.held_slice(R, str(over), MAIN, "yolo"), "a fix over the size cap", "  and the size cap holds a mode launch too")
    reg(work={"repos": [R], "ops_mode": "yolo"})
    starts(af.held_slice(R, str(pub_fix), MAIN, "dnd"), "a public publish", "  ops_mode yolo never raises a dnd launch")
    real = af.raw
    af.raw = lambda w, *a, **k: None if "--raw" in a else real(w, *a, **k)
    check(af.held_slice(R, str(money), MAIN, "yolo"), "a fix's file modes unread", "file modes that do not read hold a fix")
    af.raw = real
    attr = wt("bl-bug-12-attr", lambda w: (write(w, ".gitattributes", "*.py -diff\n"),
                                           write(w, "src/x.py", "one\n" + "x = 1\n" * 150)))
    starts(af.held_slice(R, str(attr), MAIN, "yolo"), "a fix's .gitattributes change (.gitattributes)",
           "a fix's .gitattributes that hides text from the size cap holds a mode launch (the landing's review)")
    blob = wt("bl-bug-13-blob", lambda w: (w / "src/blob.bin").write_bytes(bytes(range(256)) * 800))
    starts(af.held_slice(R, str(blob), MAIN, "yolo"), "a fix's binary (src/blob.bin)", "  and a binary the cap cannot count")
    check(af.held_slice(R, str(blob), MAIN, "dnd") is not None, True, "  under dnd too")
    af.raw = lambda w, *a, **k: None if "--name-status" in a else real(w, *a, **k)
    starts(af.held_slice(R, str(money), MAIN, "yolo"), "a fix's diff could not be read", "  and a path list that does not read")
    af.raw = real

    print("pr's re-judge: a fix branch on the sweep, tidy and chain roads, and an unattended override, as a hand-over")
    prm = load("pr_fix", B.parent.parent / "wharf" / "libexec" / "pr")
    MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")
    saved = {k: os.environ.pop(k) for k in MARKS if k in os.environ}
    os.environ["CLAUDE_CODE_SESSION_ID"] = "S1"
    here = os.getcwd()

    def rejudge(w, by, marks=None, **extra):
        """pr ready's re-judge in worktree W of a run record that says BY (and EXTRA's keys): None, or the refusal's
        words. Every /finish autofinish-run starts carries dispatch's marker, so the cases keep it set."""
        marks = {"REGATTA_UNATTENDED": "dispatch"} if marks is None else marks
        rec = Path(git(w, "rev-parse", "--absolute-git-dir")) / "claude"
        rec.mkdir(parents=True, exist_ok=True)
        (rec / "autofinish.json").write_text(json.dumps(dict({"session": "S1", "by": by, "rule": "E", "tip": git(w, "rev-parse", "HEAD")}, **extra)))
        os.environ.update(marks or {})
        os.chdir(str(w))
        try:
            return prm.refuse_sweep_gate("origin/main", "main", "ready")
        except SystemExit as e:
            return str(e)
        finally:
            os.chdir(here)
            for k in marks or {}:
                os.environ.pop(k, None)

    reg(work={"repos": [R], "ops_mode": "yolo"})
    for by in ("sweep", "tidy", "chain"):
        check("a fix over the size cap" in str(rejudge(over, by)), True, "a %s start of a fix over the cap: held at pr" % by)
    check(rejudge(over_plain, "chain"), None, "  a plain branch's chain relaunch: not this re-judge's, as on main")
    check(rejudge(over, "override", attended=True), None,
          "a person's own override (the record's attended, dispatch's marker set): its own rules")
    check(rejudge(over, "typed", attended=True), None, "  and a person's typed start")
    check("a fix over the size cap" in str(rejudge(over, "override")), True,
          "  an override no person made (no attended flag): held at pr")
    check("started by an unattended override start" in str(rejudge(over, "override")), True,
          "  its refusal names who started it, not the sweep")
    check("a fix over the size cap" in str(rejudge(over, "chain", rule="M", eff_mode="yolo")), True,
          "a fix branch's chain relaunch under rule M: re-judged by the mode road's held_slice")
    check(rejudge(over_plain, "chain", rule="M", eff_mode="yolo"), None, "  a plain branch's rule-M chain relaunch: not this re-judge's")
    real_load = prm.common.load_source
    af_torn = load("autofinish_torn", B / "autofinish")
    af_torn.repo_config = lambda *a, **k: ("off", [], ".claude/workflow.json does not parse on origin/main", [])
    prm.common.load_source = lambda name, path: af_torn if name == "autofinish" else real_load(name, path)
    check("the repo's config (.claude/workflow.json does not parse" in str(rejudge(money, "sweep")), True,
          "a fix's config that does not read: refused at pr, held by handed_held's own config read")
    af_torn.repo_config = lambda *a, **k: ("off", [], "no .claude/workflow.json on origin/main, none in repos.json", [])
    check("its config could not be read" in str(rejudge(money, "chain")), False,
          "  a repo with no list of its own: waived at pr as handed_held waives it at the start (round 2's review)")
    gated = wt("bl-bug-14-gated", add_line("modules/gated/g.py"))
    for by in ("sweep", "tidy"):
        check("its config could not be read (no .claude/workflow.json" in str(rejudge(gated, by)), True,
              "  a %s start's fix whose config read failed: refused at pr, as main's sweep road refused (the landing's review)" % by)
    prm.common.load_source = real_load
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    os.environ.update(saved)

    print("runwhy: the run record's reason")
    rw = load("runwhy", B / "runwhy.py")
    brief = "Task: Fix the drain's lost reply\nIssue: owner/logbook#12\nSteps: S6 of docs/x.md\n"
    check(rw.why("bl-bug-12-drain", brief), {"kind": "issue", "ref": "owner/logbook#12", "by": "dispatch"},
          "a brief's Issue: line is the reason, before Steps: and Task:")
    check(rw.why("t", "Task: Build S6 of docs/x.md\nSteps: regatta:docs/x.md#S6\n", depth=2),
          {"kind": "step", "ref": "regatta:docs/x.md#S6", "by": "next"}, "  then Steps:; a run's --next says next")
    check(rw.why("t", "# brief\nTask: tidy the list\n", manager="72d25e94-915c-4570"),
          {"kind": "task", "ref": "tidy the list", "by": "skipper:72d25e94"}, "  then Task:; a skipper's run names it")
    check(rw.why("t", "Steps: S10 of docs/x.md\n```\nIssue: regatta#123\n```\n> Issue: regatta#124\n"),
          {"kind": "step", "ref": "S10 of docs/x.md", "by": "dispatch"},
          "  an Issue: line in a fenced block or a quote is an example, not the brief's (round 2's review)")
    check(rw.why("t", "Steps: S10 of docs/x.md\n```\n~~~\nIssue: regatta#125\n```\n"),
          {"kind": "step", "ref": "S10 of docs/x.md", "by": "dispatch"},
          "  a ``` block holding a ~~~ line stays open: only its own marker closes it")
    check(rw.why("demo", "# demo brief\nIssue:   \n"), {"kind": "none", "ref": "demo", "by": "dispatch"},
          "  none of them (an empty Issue: is none): the topic")
    check(rw.why("demo", "", start="finish · demo", by="handed", verbs=("finish", "build")),
          {"kind": "finish", "ref": "demo", "by": "handed"}, "a --start: its NAME's verb and its caller's --why-by")
    check(rw.why("demo", start="finish · demo", by="typed", session="owner-launch"),
          {"kind": "finish", "ref": "demo", "by": "typed", "session": "owner-launch"},
          "a typed finish carries its launching session separately from the run's own id")
    for sid in (None, "", "bad id", "x" * 129, "owner\nlaunch"):
        check("session" in rw.why("demo", start="finish · demo", session=sid), False,
              "  an absent or invalid session adds no provenance: %r" % sid)
    check(rw.why("demo", "", start="look around", verbs=("finish",))["kind"], "work", "  a NAME with no verb: work")
    check(rw.why("demo", "", start="Finish · demo", verbs=("finish",))["kind"], "finish",
          "  a capitalised lead reads as the core's session_name reads it")
    sys.path.insert(0, str(B))   # run-vendor imports vendorlib beside it
    rvm = load("run_vendor_fix", B / "run-vendor")
    vb = T / "vendor-brief.md"
    vb.write_text("Task: Fix the drain\nIssue: owner/logbook#12\n")
    shim = types.SimpleNamespace(common=prm.common, HERE=B)
    check(rvm.build_verb(shim, vb), "fix", "a vendor build of a brief with an Issue: line is named fix-")
    vb.write_text("Task: Build S6\n")
    check(rvm.build_verb(shim, vb), "build", "  and any other brief build-")
    # covers-lines-dropped: prepare's message keeps the build's bug lines in the key form the publish scan passes
    vbrief = "Task: Fix o/log#5\nIssue: o/log#5 [lead-key]\nRider: o/log#6 [rider-a]\nRider: o/log#7 [rider-b]\n" \
             "Rider: o/log#8 [rider-c]\nRider: o/log#9\n"
    newest = "x\n\nLeft: o/log#8 — still broken after the round\nCovers: o/log#6 [rider-a] (half: Linux fails)\n"
    oldest = ("y\n\nCovers: o/log#6 [rider-a]\nDuplicate: o/log#7 of o/log#5\nCovers: o/log#8 [rider-c]\n"
              "Covers: o/log#9\n  Covers: o/log#2 [indented]\n")
    got = sorted(rvm.vendor_claims([newest, oldest], vbrief))
    check(got, ["Duplicate: issue [rider-b] of issue [lead-key]", "Left: issue [rider-c] — still broken after the round"],
          "prepare keeps a build's bug lines in key form, each bug's newest word, keys read from the brief; a "
          "qualified newest line decides its bug and keeps nothing, a keyless bug and an indented line are dropped")
    check(rvm.vendor_claims(["z\n\nLeft: o/log#9 [left-k] — needs its own fix\n"]),
          ["Left: issue [left-k] — needs its own fix"], "  a Left line keeps its why")
    check(rvm.vendor_claims(["n\n\nLeft: o/log#8 [rc] — broke\n", "o\n\nCovers: o/log#8 [rider-c]\n"], vbrief),
          ["Left: issue [rider-c] — broke"], "  a mistyped key on a newer line still names its ref's bug, by the brief's key")
    check(rvm.vendor_claims(["n\n\nLeft: o/log#9 — regression\n", "o\n\nCovers: issue [k9]\n"], ""),
          [], "  with no brief, a newer keyless word drops an older line whose key no ref places (fails closed)")
    check(rvm.vendor_claims(["n\n\nLeft: o/log#9 — regression\n", "o\n\nCovers: issue [k9]\n"], "Rider: o/log#9 [k9]\n"),
          ["Left: issue [k9] — regression"], "  with the brief, the newer keyless Left takes the older Covers back")
    check(rvm.vendor_claims(["n\n\nLeft: o/log#9 — regression\n", "o\n\nCovers: o/log#9\n"], ""),
          [], "  a newer line with no key anywhere decides its bug and keeps nothing")
    check(rvm.vendor_claims(["n\n\nLeft: o/log#6, o/log#7 — both out of scope\n", "o\n\nCovers: o/log#7 [rider-b]\n"], vbrief),
          ["Left: issue [rider-a], o/log#7 — both out of scope"], "  a Left naming two bugs takes back both")
    # claim-lines-edges: a line decides the bugs it lists, never one its why or its `of` target names
    check(sorted(rvm.vendor_claims(["n\n\nLeft: issue [rider-c] — same root cause as issue [rider-a]\n",
                                    "o\n\nCovers: issue [rider-a]\n"], vbrief)),
          ["Covers: issue [rider-a]", "Left: issue [rider-c] — same root cause as issue [rider-a]"],
          "claim-lines-edges: a bug named in a Left's why is not taken back")
    check(sorted(rvm.vendor_claims(["n\n\nLeft: o/log#8 — see o/log#6\n", "o\n\nCovers: o/log#6\n"], vbrief)),
          ["Covers: issue [rider-a]", "Left: issue [rider-c] — see o/log#6"], "  nor one its why names by ref")
    check(sorted(rvm.vendor_claims(["n\n\nDuplicate: o/log#7 of o/log#5\n", "o\n\nCovers: o/log#5\n"], vbrief)),
          ["Covers: issue [lead-key]", "Duplicate: issue [rider-b] of issue [lead-key]"],
          "  nor a Duplicate's `of` target")
    check(sorted(rvm.vendor_claims(["n\n\nLeft: issue [rider-a], issue [rider-b] — both later\n",
                                    "o\n\nCovers: o/log#6\nCovers: o/log#7\n"], vbrief)),
          ["Left: issue [rider-a], issue [rider-b] — both later"], "  a key-form list takes back each bug it lists")
    check(sorted(rvm.vendor_claims(["n\n\nLeft: issue [rider-a] and issue [rider-b] — both later\n",
                                    "o\n\nCovers: o/log#6\nCovers: o/log#7\n"], vbrief)),
          ["Left: issue [rider-a] and issue [rider-b] — both later"],
          "  so does one joined by `and`, as pr and ops land read it")
    # claim-lines-edges: prepare reads the whole message (`%B`) less its subject line, so a claim right under the
    # subject counts and a subject reading like a claim never does
    folded = "fix the drain\nCovers: o/log#6 [rider-a]\n\nWhy it broke.\nCovers: o/log#7 [rider-b]\n"
    check(sorted(rvm.vendor_claims([rvm.claim_text(folded)], vbrief)),
          ["Covers: issue [rider-a]", "Covers: issue [rider-b]"],
          "claim-lines-edges: a claim line right under the subject, no blank line between, is kept")
    check(rvm.vendor_claims([rvm.claim_text("Covers: o/log#6 [rider-a]\n\nThe drain, fixed.\n")], vbrief), [],
          "  a subject that is itself a claim line is never one")
    check(rvm.claim_text("one line, no newline"), "", "  a one-line message has no claim text")
    # a builder whose sandbox refuses git writes: commit_dirty copies its final answer's claim lines into its commit
    answer = ("Fixed the drain.\n\nCovers: o/log#6 [rider-a]\nLeft: o/log#8 \u2014 needs its own fix   \n"
              "Covers: o/log#7 [rider-b] (half: Linux fails)\n  Covers: o/log#2 [indented]\n> Covers: o/log#3 [quoted]\n"
              "```\nCovers: o/log#4 [fenced]\n~~~\nCovers: o/log#4 [still-fenced]\n```\n"
              "Done; Covers: o/log#5 [mid-line]\n")
    got = rvm.answer_claims(answer)
    check(got, ["Covers: o/log#6 [rider-a]", "Left: o/log#8 \u2014 needs its own fix",
                "Covers: o/log#7 [rider-b] (half: Linux fails)"],
          "  the final answer's column-0 claim lines, a qualified one too; indented, quoted, fenced and mid-line "
          "ones are none (a ~~~ line inside a ``` block leaves it open)")
    check(rvm.answer_claims(None) + rvm.answer_claims("built"), [], "  no answer, or one with no claim line: none")
    launcher = "build: codex turn 2 \u2014 committed by the launcher\n\nThe builder's sandbox ...\n\n%s\n" \
               "Co-Authored-By: Codex <x%s>\n" % ("\n".join(got), "@example.invalid")
    older = "fixture: build\n\nCovers: o/log#7 [rider-b]\nCovers: o/log#8 [rider-c]\n"
    check(sorted(rvm.vendor_claims([rvm.claim_text(launcher), rvm.claim_text(older)], vbrief)),
          ["Covers: issue [rider-a]", "Left: issue [rider-c] \u2014 needs its own fix"],
          "  copied into the launcher's commit, they read as a builder's own: its qualified Covers takes an older "
          "full Covers back (fails closed), its Left takes back the older Covers")
    check(rw.why("demo", "", probe=True)["kind"], "probe", "a probe")
    check(rw.why("t", "Issue: " + "x\x07" * 150)["ref"], "x" * 150, "a ref drops control characters")
    check(len(rw.why("t", "Task: " + "y" * 500)["ref"]), rw.REF_MAX, "  and is cut to REF_MAX")
    bf = T / "brief.md"
    bf.write_text(brief)
    r = subprocess.run([sys.executable, str(B / "runwhy.py"), "verb", "--brief", str(bf)], capture_output=True, text=True)
    check((r.returncode, r.stdout.strip()), (0, "fix"), "verb: a brief with an Issue: line names a fix")
    bf.write_text("Task: Build S6 of docs/x.md\n")
    r = subprocess.run([sys.executable, str(B / "runwhy.py"), "verb", "--brief", str(bf)], capture_output=True, text=True)
    check((r.returncode, r.stdout), (1, ""), "  one without: nothing, exit 1")
    r = subprocess.run([sys.executable, str(B / "runwhy.py"), "record", "--topic", "demo", "--start", "finish · demo",
                        "--by", "lander", "--depth", "3"], capture_output=True, text=True)
    check((r.returncode, json.loads(r.stdout or "null")), (0, {"kind": "finish", "ref": "demo", "by": "lander"}),
          "record: one line of JSON, the core's verbs read")
    r = subprocess.run([sys.executable, str(B / "runwhy.py"), "record", "--topic", "demo", "--start", "finish · demo",
                        "--by", "typed", "--session", "owner-launch"], capture_output=True, text=True)
    check((r.returncode, json.loads(r.stdout or "null")),
          (0, {"kind": "finish", "ref": "demo", "by": "typed", "session": "owner-launch"}),
          "record: the launching session survives the CLI")
    r = subprocess.run([sys.executable, str(B / "runwhy.py"), "record", "--topic", "demo", "--brief", str(T / "gone.md")],
                       capture_output=True, text=True)
    check((r.returncode, json.loads(r.stdout or "null")), (0, {"kind": "none", "ref": "demo", "by": "dispatch"}),
          "  a brief that does not read is no reason, never an error")
finally:
    shutil.rmtree(str(T), ignore_errors=True)

print("test_issue_fix: %s" % ("all passed" if not fails else "%d failed" % fails))
sys.exit(1 if fails else 0)
