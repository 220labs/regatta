"""`build-review compare --readers` (S4 of docs/review-quality-2026-12-18.md): each reader slot scored from a synthetic
ledger, each boundary of the rule, and the scope fence. No network. Run by test_build_review.sh, or alone."""
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
BR = ROOT / "modules/wharf-runs/bin/build-review"
sys.path.insert(0, str(BR.parent))
import readerscore as rs

T0 = 1798000000
TILDE = "~/" + "projects"   # one word would read as a home path to the publish gate
DEFAULTS = {k: v[0] for k, v in rs.RULE.items()}
R, C = ({"role": role, "cli": "claude", "model": "opus", "effort": "xhigh"} for role in rs.ROLES)
BOTH = [R, C]


def item(sources, sev="S2", cls="B", verdict="WRONG", file="a.py", line=1, claim="c", matched=True, sent=True):
    return {"id": claim, "sources": sources, "severity": sev, "raised_severity": sev, "verdict": verdict if matched else None,
            "class": cls if matched else None, "file": file, "line": line, "claim_hash": claim, "sent": sent, "matched": matched}


def rnd(n, rows, at, head=None, readers=BOTH, **more):
    return dict({"round": n, "at": at, "reviewed": head, "ledger": rows, "readers": readers}, **more)


def loop(rounds, branch="claude/h/b", ended=None, project="shop", **more):
    rounds = [dict(r, merge_id="%s@%s" % (branch, r["at"])) for r in rounds]
    return dict({"project": project, "branch": branch, "session": "s-" + branch, "started": rounds[0]["at"] - 1,
                 "ended": ended or rounds[-1]["at"] + 1, "outcome": "clean", "rounds": rounds}, **more)


def slot(**more):
    """A slot past its sample whose reader is alone on nothing: 60 pooled S1/S2, 60 of them A-catches."""
    return dict({"stage": "build", "role": "reviewer", "cli": "claude", "model": "opus", "effort": "xhigh", "looks": 30,
                 "pair_looks": 30, "pool": 60, "pool_a": 60, "unique": 0, "unique_a": 0, "unique_s1": 0, "unknown_s1": 0,
                 "minutes": 10.0, "usd": 3.0, "noise": 3}, **more)


class Rule(unittest.TestCase):
    def test_a_drop_needs_its_sample_and_every_bound(self):
        for want, more in (("drop", {}), ("thin", {"pair_looks": 29}), ("thin", {"pool_a": 19}), ("keep", {"pool_a": 20}),
                           # Wilson's upper bound with none alone is 3.84/(n+3.84): under 10 % from 35, under 15 % from 22
                           ("keep", {"pool_a": 34}), ("drop", {"pool_a": 35}), ("keep", {"unique": 4}), ("drop", {"unique": 3}),
                           ("keep", {"unique_a": 2}), ("keep", {"unique_s1": 1}), ("keep", {"unknown_s1": 1})):
            with self.subTest(more=more):
                self.assertEqual(rs.drop_verdict(slot(**more), DEFAULTS)[0], want)

    def test_one_reader_of_two_goes_by_the_order(self):
        for stays, mine, other in (("reviewer", {"effort": "high"}, {}), ("code-review", {}, {"effort": "medium"}),
                                   ("code-review", {"minutes": 11.0}, {}), ("reviewer", {}, {"usd": 4.0}),
                                   ("reviewer", {"minutes": 90.0}, {"minutes": None}), ("code-review", {}, {})):
            with self.subTest(stays=stays, mine=mine, other=other):
                two = [slot(**mine), slot(**dict({"role": "code-review"}, **other))]
                rs.judge_slots(two, [], DEFAULTS)
                self.assertEqual({s["role"]: s["verdict"] for s in two}, {r: "keep" if r == stays else "drop" for r in rs.ROLES})
                self.assertTrue(all(rs.ORDER in s["tie"] for s in two))
        apart = [slot(), slot(role="code-review", stage="landing")]   # another stage's readers are no pair of these
        rs.judge_slots(apart, [], DEFAULTS)
        self.assertEqual([s["verdict"] for s in apart], ["drop", "drop"])

    def swap(self, arm=(), claude=(), **more):
        row = dict({"who": "codex", "slot": "reviewer", "ran": ["m high"], "commits": 20, "pool": 100, "wall_missed": 0, "splits_open": 0,
                    "arm": dict({"caught": 80, "alone": 40, "noise": 4, "minutes": 15.0}, **dict(arm)),
                    "claude": dict({"caught": 50, "alone": 10, "noise": 2, "minutes": 10.0}, **dict(claude))}, **more)
        return rs.swap_rows(json.dumps({"slots": [row]}), DEFAULTS)[0]

    def test_a_swap_clears_every_bar_or_stays(self):
        self.assertEqual(self.swap()["verdict"], "swap")
        for want, args in (("thin", {"commits": 19}), ("thin", {"pool": 59}), ("thin", {"splits_open": 1}), ("keep", {"wall_missed": 1}),
                           ("keep", {"arm": {"noise": 5}}), ("keep", {"arm": {"minutes": 15.1}}), ("keep", {"arm": {"minutes": None}}),
                           ("keep", {"claude": {"minutes": None}})):
            with self.subTest(args=args):
                self.assertEqual(self.swap(**args)["verdict"], want)
        inside = self.swap(arm={"caught": 35, "alone": 10}, claude={"alone": 25})    # 15 points under: in the margin, a tie
        self.assertEqual((inside["verdict"], inside["tie"]), ("keep", rs.ORDER))
        out = self.swap(arm={"caught": 34, "alone": 10}, claude={"alone": 26})
        self.assertEqual((out["verdict"], out["tie"], out["why"]), ("keep", "", "recall 16 points under"))
        ahead = self.swap(arm={"caught": 54, "alone": 30}, claude={"alone": 26})     # ahead, its lower bound not: a tie too
        self.assertEqual((ahead["verdict"], ahead["tie"]), ("keep", rs.ORDER))

    def test_a_won_swap_is_its_slots_verdict_and_a_drop_stands(self):
        won = self.swap()
        thin, gone, other, pair = slot(pair_looks=1), slot(stage="landing"), slot(role="code-review", pair_looks=1), dict(won, slot="pair")
        rs.judge_slots([thin, gone, other], [won, pair], DEFAULTS)
        self.assertEqual([(s["verdict"], s["to"]) for s in (thin, gone, other)], [("swap", "codex"), ("drop", None), ("thin", None)])

    def test_both_readers_go_only_to_an_arm_whose_pair_won(self):
        def won(who, role, gain, verdict="swap"):
            return dict(self.swap(), who=who, slot=role, gain=gain, verdict=verdict, why=who, tie="")
        reviewer, code, pair = won("v", "reviewer", 0.3), won("v", "code-review", 0.2), won("v", "pair", 0.25)
        other = won("w", "code-review", 0.4)
        for name, swaps, want in (
                ("the pair lost", [reviewer, code, won("v", "pair", 0.2, "keep")], ("v", None)), ("no pair ran", [reviewer, other], (None, "w")),
                ("the pair won", [reviewer, code, pair], ("v", "v")), ("the pair's arm, not the best alone", [reviewer, code, other, pair], ("v", "v")),
                ("one role alone", [reviewer, pair], ("v", None))):
            with self.subTest(name):
                two = [slot(unique=30), slot(role="code-review", unique=30)]
                rs.judge_slots(two, swaps, DEFAULTS)
                self.assertEqual(tuple(s["to"] for s in two), want)
                self.assertEqual([s["verdict"] for s in two], ["swap" if to else "keep" for to in want])
                self.assertEqual([bool(s["tie"]) for s in two], [len(swaps) > 1 and name in ("the pair lost", "no pair ran") and not to for to in want])
        for more, want in (({}, None), ({"stage": "landing"}, "w")):     # beside a drop that was judged against it, and not
            gone, stays = slot(**more), slot(role="code-review", unique=30)
            rs.judge_slots([gone, stays], [reviewer, other, dict(pair, who="w")], DEFAULTS)
            self.assertEqual((gone["verdict"], stays["to"], stays["verdict"], "drop goes first" in stays["tie"]), ("drop", want, "swap" if want else "keep", not want))
        small = slot(effort="high", pair_looks=3)     # the dropped reader's own slot at another effort may be swapped
        rs.judge_slots([slot(), small, slot(role="code-review", unique=30)], [reviewer], DEFAULTS)
        self.assertEqual(small["to"], "v")
        apart = [slot(unique=30), slot(role="code-review", stage="landing", unique=30)]   # one reader of each stage
        rs.judge_slots(apart, [reviewer, other], DEFAULTS)
        self.assertEqual([s["to"] for s in apart], ["v", "w"])

    def test_a_replay_file_of_another_shape_is_refused(self):
        for text in ("{", "[]", "{}", '{"slots": [{"who": "x"}]}', '{"slots": [{"arm": 1, "claude": 2}]}'):
            with self.subTest(text=text), self.assertRaises(rs.BadReplay):
                rs.swap_rows(text, DEFAULTS)
        for side in ("arm", "claude"):
            for key in ("caught", "alone", "noise"):
                for bad in (None, "4", float("nan")):
                    with self.subTest(side=side, key=key, bad=bad), self.assertRaises(rs.BadReplay):
                        self.swap(**{side: {key: bad}})

    def test_the_rules_words(self):
        self.assertEqual(rs.parse_rule(["looks=60,a=7.5"]), (dict(DEFAULTS, looks=60, a=7.5), ""))
        for word in ("looks=29", "items=1", "a=101", "a=-1", "a", "b=1", "a=1,a=2", "a=nan", "a=1e1"):
            with self.subTest(word=word):
                got, why = rs.parse_rule([word])
                self.assertEqual(got, DEFAULTS)
                self.assertTrue(why)

    def test_the_poisson_bound_is_the_exact_one(self):
        for k, n, want in ((0, 30, 0.123), (1, 30, 0.186), (2, 30, 0.241), (13, 15, 1.482)):
            self.assertAlmostEqual(rs.poisson_upper(k, n), want, 3)
        self.assertIsNone(rs.poisson_upper(0, 0))


class Read(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.t = Path(temp.name).resolve()
        self.logs, self.config, self.projects = self.t / "logs", self.t / "config", self.t / "projects"
        for d in (self.logs / "calls", self.config, self.projects):
            d.mkdir(parents=True)
        (self.config / "home").write_text(str(ROOT) + "\n")
        (self.config / "projects").write_text(str(self.projects) + "\n")
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.t), REGATTA_CONFIG=str(self.config), PYTHONDONTWRITEBYTECODE="1",
                        PYTHONUTF8="1", GIT_CONFIG_GLOBAL=os.devnull)

    def write(self, loops, gates=(), calls=()):
        (self.logs / "build-review.jsonl").write_text("".join(json.dumps(d) + "\n" for d in loops))
        (self.logs / "review-gate.jsonl").write_text("".join(json.dumps(d) + "\n" for d in gates))
        (self.logs / "calls" / "2026-12-20.csv").write_text("session,agent,skill,cost,first,last,project\n" + "".join(
            ",".join(map(str, c if len(c) == 7 else (*c, "shop"))) + "\n" for c in calls))

    def call(self, *args, rc=0):
        p = subprocess.run([sys.executable, str(BR), "compare", "--readers", "--logs", str(self.logs), *args], env=self.env,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, rc, p.stderr)
        return p

    def read(self, *args):
        d = json.loads(self.call("--json", *args).stdout)
        return d, {(s["stage"], s["role"], s["cli"]): s for s in d["slots"]}

    def repo(self):
        """A checkout of two commits: the second puts two lines above line 1 of a.py, rewrites `three` and leaves b.py."""
        repo = self.projects / "shop"
        heads = []
        for text in ("one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nten\n",
                     "new\nnew\none\ntwo\nTHREE\nfour\nfive\nsix\nseven\neight\nnine\nten\n"):
            repo.mkdir(exist_ok=True)
            (repo / "a.py").write_text(text)
            (repo / "b.py").write_text("b\n")
            for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"]):
                subprocess.run(["git", "-C", str(repo), *args], check=True, env=self.env, stdin=subprocess.DEVNULL)
            heads.append(subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, env=self.env, capture_output=True,
                                        text=True).stdout.strip())
        return str(repo), heads

    def test_one_look_is_counted_by_who_raised_what(self):
        rows = [item([R], "S1", "B", claim="1"), item([C], "S2", "A", claim="2"), item(BOTH, claim="3"), item([C], "S3", claim="4"),
                item([C], verdict="OK-BUT", claim="5"), item(BOTH, matched=False, claim="6"), item([R], verdict="CARRIED", claim="9"), item([R], "S3", sent=False, matched=False, claim="7"),
                item([], "S1", claim="8", matched=False) | {"verdict": "WRONG", "raised_severity": None}]
        self.write([loop([rnd(1, rows, T0), rnd(2, [item([R], claim="n")], T0 + 9, narrow={"from": "x"})])])
        d, s = self.read()
        r, c = s["build", "reviewer", "claude"], s["build", "code-review", "claude"]
        self.assertEqual((d["looks"], d["narrow"], d["sent"], d["unmatched"], d["unknown_raiser"]), (1, 1, 7, 1, 1))
        for got, want in ((r, dict(raised=5, sent=4, unmatched=1, catches=2, a_catches=1, s1=1, unique=1, unique_a=1, unique_s1=1, noise=0,
                                   peer_misses=1, pool=3, pool_a=2, unknown_s1=1, misses_a=1)),
                          (c, dict(raised=5, sent=5, unmatched=1, catches=2, a_catches=1, s1=0, unique=1, unique_a=1, unique_s1=0, noise=1,
                                   peer_misses=1, pool=3, pool_a=2, unknown_s1=1, misses_a=1))):
            self.assertEqual({k: got[k] for k in want}, want)
        self.assertEqual((r["later_misses"], d["left_out"]["unread_lines"], r["verdict"]), (0, 1, "thin"))   # no commit to map by

    def test_a_look_whose_items_met_no_verdict_fills_no_sample(self):
        block = item([], claim="b", matched=False, file="## 1") | {"verdict": "WRONG", "raised_severity": None, "severity": "S?"}
        blind = [item([R], matched=False), item([C], matched=False, claim="d"), block, dict(block, claim_hash="e")]
        loops = [loop([rnd(1, [item(BOTH, cls="A"), item(BOTH, cls="A", claim="d", line=9)], T0 + i)], "b%d" % i) for i in range(29)]
        self.write([*loops, loop([rnd(1, blind, T0 + 99)], "blind"), loop([rnd(1, [], T0 + 200)], "blind", session="f", phase="finish")])
        d, s = self.read()
        self.assertEqual((d["looks"], d["left_out"]["unjudged"], s["build", "reviewer", "claude"]["verdict"]), (30, 1, "thin"))
        self.assertEqual([(t["landings"], t["shared"]) for t in d["reference"]], [(1, 0)])   # nobody knows what that build found

    def test_a_severity_that_does_not_read_is_the_one_raised_or_maybe_an_s1(self):
        shared = [item(BOTH, cls="A", claim=str(i), line=9 * i) for i in range(2)]
        block = item([], claim="b", matched=False) | {"verdict": "WRONG", "raised_severity": None}
        for name, row, want in (
                ("read", item([R], "S1") | {"severity": "S1"}, (1, 1, 0, 0)), ("raised at S1", item([R], "S1") | {"severity": "S?"}, (1, 1, 0, 1)),
                ("raised at S2", item([R], "S2") | {"severity": "S?"}, (1, 0, 0, 1)), ("raised at none", item([R], "S?"), (0, 0, 1, 1)),
                ("an unpaired S1", block | {"severity": "S1"}, (0, 0, 1, 0)), ("an unpaired one", block | {"severity": "S?"}, (0, 0, 1, 1))):
            with self.subTest(name):
                self.write([loop([rnd(1, [*shared, row] if not i else shared, T0 + i)], "b%d" % i) for i in range(30)])
                d, s = self.read()
                r = s["build", "reviewer", "claude"]
                self.assertEqual((r["unique"], r["unique_s1"], r["unknown_s1"], d["severity_unread"]), want)
                self.assertEqual(r["verdict"], "drop" if name == "raised at S2" else "keep")

    def test_since_picks_what_is_counted_and_not_what_came_first(self):
        day = 86400
        calls = [("one", "reviewer", "", 6, "2026-12-%dT10:00:00Z" % d, "2026-12-%dT10:20:00Z" % d) for d in (18, 25)]
        fin = dict(phase="finish")
        self.write([loop([rnd(1, [], T0 - 5 * day)], "a", session="one"), loop([rnd(1, [], T0)], "b", session="one"),
                    loop([rnd(1, [], T0 - 5 * day)], "c"), loop([{"round": 1, "at": T0 - 4 * day}], "c", session="f1", **fin),
                    loop([rnd(1, [item([C])], T0)], "c", session="f2", **fin),
                    loop([rnd(1, [item([R])], T0 - 6 * day)], "e", session="e1", outcome="cap"), loop([rnd(1, [], T0 - 5 * day)], "e"),
                    loop([rnd(1, [item([C])], T0)], "e", session="f3", **fin)], calls=calls)
        for since in ("2026-10-30", "2026-12-20"):
            with self.subTest(since=since):
                d, s = self.read("--since", since)
                r = s["build", "reviewer", "claude"]
                self.assertEqual((r["usd"], r["minutes"]), (6, None))
                self.assertEqual([(t["landings"], t["s12"], t["build_s12"]) for t in d["reference"]], [(1, 1, 1)])   # `c` had a look before
        self.assertEqual((d["looks"], self.read()[0]["looks"]), (3, 7))

    def test_a_later_catch_on_an_unchanged_line_is_a_miss(self):
        repo, (old, new) = self.repo()
        first = [item([R], file="a.py", line=8, claim="mine", verdict="OK-BUT"), item([C], file="b.py", line=1, claim="known")]
        later = [item([C], "S1", file="a.py", line=10, claim="x"),        # line 8 before: the reviewer had raised it, refuted
                 item([C], file="a.py", line=3, claim="y"),               # line 1 before
                 item([C], file="a.py", line=5, claim="z"),               # the rewritten line
                 item([C], file="b.py", line=1, claim="w"),               # confirmed in the first look
                 item([C], file="gone.py", line=1, claim="v"),            # no such file
                 item([C], file="a.py", line=12, claim="t")]              # line 10 before: near `x`, and a finding of its own
        again = [item([C], file="a.py", line=3, claim="y"), item([C], file="a.py", line=1, claim="u", verdict="OK-BUT")]
        self.write([loop([rnd(1, first, T0, old)], repo=repo), loop([rnd(1, later, T0 + 50, new), rnd(2, again, T0 + 60, new)], repo=repo,
                                                                    phase="finish", session="f")])
        d, s = self.read()
        r, c = s["build", "reviewer", "claude"], s["build", "code-review", "claude"]
        self.assertEqual((r["peer_misses"], r["later_misses"], r["misses_a"]), (1, 1, 0))
        self.assertEqual((c["peer_misses"], c["later_misses"], c["misses_a"], c["recall"]), (0, 3, 1, 0.25))
        self.assertEqual(d["left_out"]["unread_lines"], 1)
        below = Path(repo) / "sub"
        below.mkdir()
        self.assertEqual(self.read("--repo", str(below))[0]["slots"], d["slots"])   # a path is the checkout's, wherever git stands
        self.assertEqual(s["landing", "reviewer", "claude"]["later_misses"], 0)   # `y` again: its own look had confirmed it

    def test_minutes_and_costs_are_told_or_unknown(self):
        high = dict(R, effort="high")
        vendor = [dict(x, cli="codex", model="gpt", effort="high") for x in BOTH]
        turns = [{"role": role, "seconds": s, "tokens": {"input_tokens": 100, "output_tokens": 10, "total_tokens": 999,
                                                         "cached_input_tokens": 90, "cache_read_tokens": 1000, "thinking_tokens": 5}}
                 for role, s in (("reviewer", 60), ("reviewer-continue", 600), ("reformat", 30), ("code-review", 120), ("verifier", 900))]
        found = [item([C])]
        self.write([loop([rnd(1, found, T0)], "b1", session="one"), loop([rnd(1, [], T0), rnd(2, [], T0 + 5)], "b2", session="two", phase="finish"),
                    loop([rnd(1, found, T0, readers=[high, C])], "b3", session="mixed"), loop([rnd(1, [], T0, readers=[high, C])], "b4", session="bare"),
                    loop([rnd(1, [], T0, readers=vendor, turns=turns)], "b5", session="codex:1"),
                    loop([rnd(1, [], T0, readers=[dict(R, model="mix")]), rnd(2, [], T0 + 5, readers=[dict(high, model="mix")])], "b6", session="both")],
                   calls=[("one", "reviewer", "", 2, "2026-12-20T10:00:00Z", "2026-12-20T10:10:00Z"),
                          ("one", "code-reviewer", "", 1, "2026-12-20T10:00:00Z", "2026-12-20T10:12:00Z"),
                          ("one", "general-purpose", "code-review", 3, "2026-12-20T10:01:00Z", "2026-12-20T10:16:00Z"),
                          ("one", "reviewer-high", "", 50, "2026-12-20T11:00:00Z", "2026-12-20T11:09:00Z"),
                          ("two", "reviewer", "", 8, "2026-12-20T10:00:00Z", "2026-12-20T15:00:00Z"),
                          ("mixed", "reviewer-high", "", 9, "2026-12-20T10:00:00Z", "2026-12-20T10:30:00Z"),
                          ("bare", "reviewer-high", "", 1, "2026-12-20T10:00:00Z", "2026-12-20T10:03:00Z"),
                          ("both", "reviewer", "", 6, "2026-12-20T10:00:00Z", "2026-12-20T10:10:00Z"),
                          ("both", "reviewer-high", "", 2, "2026-12-20T11:00:00Z", "2026-12-20T11:04:00Z"),
                          ("another", "reviewer", "", 99, "2026-12-20T10:00:00Z", "2026-12-20T10:03:00Z")])
        d, _ = self.read()
        got = {(s["stage"], s["role"], s["cli"], s["effort"]): tuple(s[k] for k in ("minutes", "alone", "usd", "tokens")) for s in d["slots"] if s["model"] != "mix"}
        self.assertEqual({s["effort"]: (s["minutes"], s["usd"]) for s in d["slots"] if s["model"] == "mix"}, {"xhigh": (10, 6), "high": (4, 2)})
        self.assertEqual(got["build", "reviewer", "claude", "xhigh"], (10, 0, 2, None))
        self.assertEqual(got["build", "code-review", "claude", "xhigh"], (16, 6, 4, None))
        self.assertEqual(got["landing", "reviewer", "claude", "xhigh"], (None, None, 4, None))   # two reads in one session: shared, no wall
        self.assertEqual(got["build", "reviewer", "claude", "high"], (3, None, 1, None))         # `mixed` ran a verifier under the same name
        self.assertEqual(got["build", "reviewer", "codex", "high"], (11.5, 11.5, None, 3330))
        self.assertEqual(got["build", "code-review", "codex", "high"], (2, 2, None, 1110))

    def test_a_token_price_is_the_mean_looks(self):
        vendor = [dict(x, cli="codex", model="gpt", effort="high") for x in BOTH]
        turns = lambda n: [{"role": "reviewer", "seconds": 60, "tokens": {"input_tokens": n}}]
        self.write([loop([rnd(1, [item([dict(R, cli="codex", model="gpt", effort="high")], cls="A")] if i == 0 else [], T0, readers=vendor,
                              turns=turns(n))], "b%d" % i, session="codex:%d" % i) for i, n in enumerate((100, 100, 1000))])
        s = {x["role"]: x for x in self.read()[0]["slots"]}["reviewer"]
        self.assertEqual((s["pair_looks"], s["unique_a"], s["tokens"], s["tokens_per_unique_a"]), (3, 1, 100, 1200))

    def test_the_token_kinds_counted_inside_are_the_builds(self):
        import buildend
        self.assertEqual(set(rs.INSIDE), {k for kinds in buildend.INSIDE.values() for k in kinds} | {"total_tokens"})

    def test_two_unmerged_items_on_one_defect_are_both_readers(self):
        codex = [dict(x, cli="codex") for x in BOTH]
        two = [item([R], "S2", "B", line=7, claim="r"), item([C], "S1", "A", line=9, claim="c"), item([C], line=30, claim="o"),
               item([R], line=30, verdict="OK-BUT", claim="p"), item([C], line=31, claim="q")]
        gate = {"project": "shop", "phase": "build", "ts": "2026-12-23T12:00:00+0000", "items": [], "opus_ok": False, "merge_id": "b2@%d" % T0}
        self.write([loop([rnd(1, two, T0, readers=codex)], "b1"), loop([rnd(1, two, T0)], "b2"), loop([rnd(1, two, T0, readers=[
            dict(x, model="merged") for x in BOTH])], "b3")], [gate])
        d = self.read()[0]
        got = {(s["role"], s["cli"], s["model"]): tuple(s[k] for k in ("catches", "a_catches", "s1", "unique", "pool", "peer_misses", "noise")) for s in d["slots"]}
        for who in (("codex", "opus"), ("claude", "opus")):     # a vendor's round, and one whose merge model did not answer
            self.assertEqual((got[("reviewer",) + who], got[("code-review",) + who]), ((1, 1, 1, 0, 3, 2, 1), (3, 1, 1, 2, 3, 0, 0)))
        self.assertEqual((got["reviewer", "claude", "merged"], got["code-review", "claude", "merged"]), ((1, 0, 0, 1, 4, 3, 1), (3, 1, 1, 3, 4, 1, 0)))
        self.assertEqual(d["sent"], 15)

    def test_the_nearest_unmerged_items_pair_in_any_row_order(self):
        wall, other = item([R], "S1", line=7, claim="w"), item([R], line=10, claim="r")
        for name, rows, want in (
                ("by line", [wall, other, item([C], line=10, claim="c")], [("S1", ["reviewer"]), ("S2", list(rs.ROLES))]),
                ("a tie, by severity", [wall, dict(other, line=11), item([C], line=9, claim="c")], [("S1", ["reviewer"]), ("S2", list(rs.ROLES))]),
                ("by claim", [wall, other, item([C], line=9, claim="w")], [("S1", list(rs.ROLES)), ("S2", ["reviewer"])])):
            for order in itertools.permutations(rows):
                with self.subTest(name, order=[r["claim_hash"] for r in order]):
                    self.assertEqual(sorted((r["severity"], sorted(rs.raisers(r), key=rs.ROLES.index)) for r in rs.joined(list(order))), want)

    def test_the_landings_first_look_scores_a_clean_build(self):
        codex = [dict(x, cli="codex") for x in BOTH]
        fin = dict(phase="finish")
        loops = [loop([rnd(1, [item([R])], T0, readers=codex)], "b1"), loop([rnd(1, [item([C], cls="A")], T0 + 50), rnd(2, [item([C])], T0 + 60)], "b1", session="f1", **fin),
                 loop([rnd(1, [], T0, readers=codex)], "b2"),                                               # its landing kept a gate line alone
                 loop([rnd(1, [], T0, readers=codex)], "b3", outcome="cap"), loop([rnd(1, [item([C])], T0 + 50)], "b3", session="f3", **fin),
                 loop([rnd(1, [], T0, readers=codex)], "b4"),                                               # a landing round with no ledger came first
                 loop([{"round": 1, "at": T0 + 50}, rnd(2, [], T0 + 60)], "b4", session="f4", **fin),
                 loop([rnd(1, [], T0, readers=codex)], "b5"), loop([rnd(1, [], T0 + 20)], "b5", session="cap", outcome="cap"),   # capped since
                 loop([rnd(1, [item([R]), item([C], line=50, claim="d")], T0 - 90, readers=codex)], "b2", session="b2-cap", outcome="cap"),    # clean since
                 loop([rnd(1, [item([C])], T0 + 50)], "b5", session="f5", **fin),
                 loop([{"round": 1, "at": T0, "found": 3, "readers": codex}], "b6"),                        # nobody knows its share
                 loop([rnd(1, [item([C]), item([C], line=40)], T0 + 50)], "b6", session="f6", **fin),
                 loop([rnd(1, [], T0, "abcdef1", readers=codex)], "b7"),                                    # the landing read the same commit
                 loop([rnd(1, [], T0)], "b8"), loop([rnd(1, [item([C])], T0 + 50, readers=codex)], "b8", session="v8", review="landing"),
                 loop([rnd(1, [], T0, readers=codex)], "b10"), loop([rnd(1, [], T0, readers=codex)], "b11"), loop([rnd(1, [], T0, readers=codex)], "b12"),
                 loop([{"round": 1, "at": T0 + 30}], "b12", session="v12", review="landing")]    # a vendor's landing round came first, no ledger
        gate = {"project": "shop", "phase": "finish", "ts": "2026-12-23T12:00:00+0000", "items": []}
        gates = [dict(gate, branch="b1", merge_id="b1@%d" % (T0 + 50), audit=True), dict(gate, branch="b2", head="h2", merge_id="q"),
                 dict(gate, branch="b7", head="abcdef1", merge_id="y", audit=True), dict(gate, branch="b9", head="h9", merge_id="z"),
                 dict(gate, branch="b10", head="h10", merge_id="x", phase="build"),                         # a build round's own gate line
                 dict(gate, branch="b11", head="h11", merge_id="w", readers=codex), dict(gate, branch="b12", head="h12", merge_id="v")]
        self.write(loops, gates)
        d, s = self.read()
        (t,) = d["reference"]
        self.assertEqual({k: t[k] for k in ("arm", "landings", "any", "s12", "a", "s1", "build_s12", "shared", "shared_s12", "audited", "audited_a", "verdict")},
                         dict(arm="codex", landings=4, any=2, s12=3, a=1, s1=0, build_s12=3, shared=3, shared_s12=1, audited=2, audited_a=1,
                              verdict="thin"))
        self.assertEqual((d["left_out"]["vendor_landings"], s["landing", "code-review", "codex"]["catches"]), (2, 1))
        self.assertIn("75% (3 landings)", self.call().stdout)

    def test_a_third_blind_reader_beside_the_pair_makes_no_arm(self):
        pair = [{"role": "reviewer", "cli": "claude"}, {"role": "code-review", "cli": "claude"}]
        self.assertEqual(rs.clis_of({"readers": pair + [{"role": "third-reader", "cli": "antigravity"}]}, None), {"claude"})
        self.assertEqual(rs.clis_of({"readers": [dict(r, cli="antigravity") for r in pair]}, None), {"antigravity"})
        for role, known in (("third-reader", True), ("reviewer", True), ("somebody", False)):
            self.assertIs(rs.raiser_known({"sources": [{"role": role}]}), known, role)
        self.assertFalse(rs.raiser_known({"sources": []}))

    def test_a_credit_needs_thirty_audited_looks_under_the_bar(self):
        for n, sev, want in ((29, [], "thin"), (30, ["A"], "credit"), (30, ["A", "A"], "read"), (30, ["S1"], "read"), (30, ["S?"], "read")):
            with self.subTest(n=n, sev=sev):
                loops, gates = [], []
                for i in range(n):
                    b, row = "b%d" % i, [item([R], sev[i] if sev[i] != "A" else "S2", "A")] if i < len(sev) else []
                    loops += [loop([rnd(1, [], T0 + i)], b), loop([rnd(1, row, T0 + 100 + i)], b, session="f" + b, phase="finish")]
                    gates.append({"project": "shop", "branch": b, "phase": "finish", "ts": "2026-12-23T12:00:00+0000", "items": [],
                                  "merge_id": "%s@%d" % (b, T0 + 100 + i), "audit": True})
                self.write(loops, gates)
                self.assertEqual([t["verdict"] for t in self.read()[0]["reference"]], [want])

    def test_a_landing_gate_with_no_round_is_unscored(self):
        gate = {"project": "shop", "phase": "finish", "audit": True, "items": []}
        sent = dict(gate, ts="2026-12-23T12:00:00+0000", items=[{"severity": "S1", "sources": ["reviewer"]}])
        quiet = dict(gate, ts="2026-12-23T13:00:00+0000")
        loops = [loop([rnd(1, [], T0)], "b%d" % i) for i in range(6)]
        gates = [dict(sent, branch="b0", head="h0", merge_id="m0"),                                                  # an attended landing's
                 dict(sent, branch="b1", head="h1", merge_id="m1"), dict(quiet, branch="b1", head="i1", merge_id="n1"),   # read again since
                 dict(sent, branch="b2", head="abcdef2", merge_id="m2"), dict(sent, branch="b3", head="h3", merge_id="b3@%d" % (T0 + 100000)),
                 dict(quiet, branch="b4", head="h4", merge_id="m4"),
                 {k: v for k, v in dict(sent, branch="b5", head="h5").items() if k != "items"}, dict(quiet, branch="b5", head="i5", merge_id="n5")]
        # a gate whose round is kept is that round's, by the head it read or by its merge
        loops += [loop([rnd(1, [item([R], "S1")], T0 + 100000, "abcdef2")], "b2", session="f2", phase="finish"),
                  loop([rnd(1, [], T0 + 100000)], "b3", session="f3", phase="finish")]
        self.write(loops, gates)
        d, _ = self.read()
        self.assertEqual([(t["landings"], t["s1"]) for t in d["reference"]], [(3, 1)])
        self.assertEqual(d["left_out"]["unscored_landings"], 2)
        self.assertIn("2 with no record of what their items came to", self.call().stdout)

    def test_a_credit_waits_for_the_audited_landings_nobody_scored(self):
        gate = {"project": "shop", "phase": "finish", "audit": True, "ts": "2026-12-23T12:00:00+0000", "items": []}
        sent = [{"severity": "S1", "sources": ["reviewer"]}]
        loops = [loop([rnd(1, [], T0)], "b%d" % i) for i in range(31)]
        gates = [dict(gate, branch="b%d" % i, head="%07x" % i, merge_id="m%d" % i) for i in range(30)]
        last = dict(gate, branch="b30", head="%07x" % 30, merge_id="b30@%d" % (T0 + 100000))
        blind = rnd(1, [item([R], "S1", matched=False)], T0 + 100000, "%07x" % 30)
        plain = {k: v for k, v in blind.items() if k != "ledger"}
        for name, more, line, want in (
                ("quiet", [], last, ("credit", 31, 0)), ("no round", [], dict(last, items=sent), ("read", 30, 1)),
                ("not audited", [], dict(last, items=sent, audit=False), ("credit", 30, 1)),
                ("a round no verdict met", [loop([blind], "b30", session="f", phase="finish")], dict(last, items=sent), ("read", 30, 1)),
                ("a round with no ledger", [loop([plain], "b30", session="f", phase="finish")], dict(last, items=sent), ("read", 30, 1))):
            with self.subTest(name):
                self.write([*loops, *more], [*gates, line])
                d, _ = self.read()
                self.assertEqual([(t["verdict"], t["landings"], d["left_out"]["unscored_landings"]) for t in d["reference"]], [want])

    def test_the_reference_is_the_builds_own_readers(self):
        codex = [dict(x, cli="codex") for x in BOTH]
        five, one = [item([R], line=9 * i, claim=str(i)) for i in range(5)], [item([C])]
        cap, fin, person = dict(outcome="cap"), dict(phase="finish"), dict(phase="attended")
        self.write([loop([rnd(1, five, T0, readers=codex)], "a", session="a1", **cap), loop([rnd(1, [], T0 + 10)], "a"),   # another CLI's catches
                    loop([rnd(1, one, T0 + 50)], "a", session="a2", **fin),
                    loop([rnd(1, one, T0)], "b", session="b1", **cap), loop([{"round": 1, "at": T0 + 9, "ledger": [], "reviewers": []}, rnd(2, [], T0 + 10)], "b"),
                    loop([rnd(1, one, T0 + 50)], "b", session="b2", **fin),
                    loop([rnd(1, [], T0)], "c"), loop([rnd(1, five, T0 + 20)], "c", session="c1", **person),      # a person's loop caught them
                    loop([rnd(1, [], T0 + 50)], "c", session="c2", **fin),
                    loop([rnd(1, five, T0 - 90)], "d", session="d1", **person), loop([rnd(1, [], T0)], "d"),      # before the build, and after the look
                    loop([rnd(1, [], T0 + 50)], "d", session="d2", **fin), loop([rnd(1, five, T0 + 90)], "d", session="d3", **person)])
        d, _ = self.read()
        self.assertEqual([(t["arm"], t["landings"], t["s12"], t["shared"], t["build_s12"]) for t in d["reference"]], [("claude", 3, 2, 2, 1)])
        self.assertEqual(d["left_out"]["attended_landings"], 1)
        self.assertIn("1 an attended loop read first", self.call().stdout)

    def test_thin_then_a_verdict_at_thirty_looks(self):
        shared = [item(BOTH, cls="A", claim=str(i)) for i in range(2)]
        for n, want in ((29, {"thin"}), (30, {"keep", "drop"})):
            self.write([loop([rnd(1, shared, T0 + i)], "b%d" % i) for i in range(n)])
            _, s = self.read()
            self.assertEqual({x["verdict"] for x in s.values()}, want)
        out = self.call().stdout
        self.assertIn("drop: alone on at most", out)
        self.assertIn(rs.ORDER, out)

    def test_a_round_counts_once_and_an_unjudged_one_not(self):
        one = loop([rnd(1, [item([R])], T0)])
        reopened = dict(one, ended=T0 + 99, rounds=[*one["rounds"], rnd(2, [item([R], matched=False)], T0 + 50)])
        self.write([reopened, one, {"kind": "diverge", "project": "shop", "branch": "b"}, loop([{"round": 1, "at": T0}], "old")])
        (self.logs / "peer").mkdir()
        (self.logs / "peer" / "build-review.jsonl").write_text(json.dumps(one) + "\n{torn\n[]\n")
        d, _ = self.read()
        self.assertEqual((d["looks"], d["left_out"]["unjudged"]), (1, 1))
        self.assertEqual(self.read("--since", "2027-01-01")[0]["looks"], 0)
        self.assertIn("no round with a finding ledger", self.call("--since", "2027-01-01").stdout)

    @unittest.skipIf(os.geteuid() == 0, "root opens every folder")
    def test_a_hosts_folder_that_does_not_open_refuses_the_read(self):
        peer = self.logs / "peer"
        (peer / "calls").mkdir(parents=True)
        self.write([loop([rnd(1, [item([R])], T0)], "here")])
        (peer / "build-review.jsonl").write_text(json.dumps(loop([rnd(1, [item([R])], T0)], "there")) + "\n")
        self.assertEqual(self.read()[0]["looks"], 2)
        for folder, mode in ((peer, 0o000), (peer, 0o600), (peer / "calls", 0o000), (self.logs, 0o300)):
            with self.subTest(folder=folder.name, mode=oct(mode)):
                folder.chmod(mode)
                try:
                    p = self.call(rc=3)
                finally:
                    folder.chmod(0o700)
                self.assertEqual(p.stdout, "")
                self.assertIn("the log folder %s does not open" % folder.name, p.stderr)

    def test_the_configs_rule_is_the_one_judged_by(self):
        self.write([loop([rnd(1, [item(BOTH, cls="A")], T0)])])
        (self.config / "wharf-runs").mkdir()
        for text, want in (("looks=60,\na=8\n", dict(DEFAULTS, looks=60, a=8)), ("looks=5\n", DEFAULTS)):
            (self.config / "wharf-runs" / "reader-rule").write_text(text)
            self.assertEqual(self.read()[0]["rule"], want)
        self.assertIn("the defaults", self.call().stderr)

    def test_an_odd_record_ends_no_read_and_a_torn_calls_file_does(self):
        good = loop([rnd(1, [item([R])], T0)])
        turn = {"role": "reviewer", "seconds": 60, "tokens": [1]}
        odd = [dict(good, **{k: v}) for k, v in (("project", ["shop"]), ("branch", {}), ("session", [1]), ("phase", ["build"]), ("started", [1]))]
        big = loop([dict(rnd(1, [item([R], line=None)], 10 ** 400), merge_id=[1])], "odd", ended=T0)
        big["rounds"][0]["merge_id"] = [1]
        self.write([good, *odd, big, loop([rnd(1, [], T0, readers=[dict(R, cli="codex")], turns=[turn])], "t")],
                   [dict(items=[], ts="2026-12-23T12:00:00+0000", project=["shop"], branch={}, merge_id=[1], phase="finish")],
                   [("s-claude/h/b", "reviewer", "x" * 140000, 2, "2026-12-20T10:00:00Z", "2026-12-20T10:10:00Z")])
        d, s = self.read()
        self.assertEqual((d["looks"], s["build", "reviewer", "claude"]["usd"]), (3, 2))   # `started` a list: the same round again
        day = self.logs / "calls" / "2026-12-20.csv"
        (day.parent / "._2026-12-20.csv").write_bytes(b"\0\5\26\7\0")   # what a copy through a NAS leaves beside it
        self.assertEqual(self.read()[0]["looks"], 3)
        day.write_text(day.read_text() + 's,"an unclosed title,,1\ns,reviewer,,1\n')
        self.assertIn("2026-12-20.csv does not parse", self.call(rc=3).stderr)
        with self.assertRaises(rs.Refused):   # there, and it does not open: a folder stands for a refused mode
            list(rs.call_rows(day.parent))
        self.assertEqual(list(rs.call_rows(self.t / "gone.csv")), [])

    def test_an_odd_round_field_ends_no_read(self):
        self.registry({"quiet": {"confidential": True, "repos": ["org/vault"]}})
        odd = [dict(rnd(1, [], T0), **more) for more in ({"at": [1]}, {"round": [1]}, {"reviewed": ["x"]}, {"readers": None, "reviewers": [1]})]
        rows = [loop([rnd(1, [item([R])], T0)], "ok")]
        rows += [dict(rows[0], branch="o%d" % i, session="o%d" % i, phase=phase, rounds=[dict(r, merge_id="o%d" % i)])
                 for i, (r, phase) in enumerate((r, phase) for r in odd for phase in ("build", "finish"))]
        self.write([*rows, dict(rows[0], branch="nul", repo="/srv/\0"), dict(rows[0], branch="torn", worktree="/srv/\ud800/x")])
        d, _ = self.read()
        self.assertEqual((d["looks"], d["left_out"]["fenced"]), (9, 2))

    def test_a_joined_defect_is_known_at_both_its_lines(self):
        repo, (_, new) = self.repo()
        codex = [dict(x, cli="codex") for x in BOTH]
        first = [item([R], cls="B", line=4, claim="r"), item([C], cls="A", line=7, claim="c")]
        self.write([loop([rnd(1, first, T0, new, codex), rnd(2, [item([C], line=9, claim="new")], T0 + 9, new)], repo=repo)])
        for s in self.read()[0]["slots"]:
            if s["cli"] == "codex":
                self.assertEqual((s["catches"], s["a_catches"], s["unique"], s["later_misses"]), (1, 1, 0, 0))

    def test_a_replay_alone_is_printed(self):
        self.write([])
        arm = {"caught": 80, "alone": 40, "noise": 4, "minutes": 15.0}
        (self.t / "replay.json").write_text(json.dumps({"slots": [{"who": "codex", "slot": "pair", "ran": [], "commits": 3, "pool": 100, "wall_missed": 0,
                                                                  "splits_open": 0, "arm": arm, "claude": arm}]}))
        self.assertIn("codex, pair | 3", self.call("--replay", str(self.t / "replay.json")).stdout)

    def registry(self, scopes):
        path = self.t / "repos.json"
        path.write_text(json.dumps({"repos": {"shop": {}, "org/vault": {}}, "scopes": scopes}))
        self.env["CLAUDE_REPOS_JSON"] = str(path)

    def test_a_confidential_scopes_lines_are_never_decoded(self):
        self.registry({"quiet": {"confidential": True, "repos": ["org/vault", "org/attic", "sealed/*", "a/b/*"]}, "open": {"repos": ["shop"]}})
        far = "/srv/else/projects/org/vault"
        hidden = [loop([rnd(1, [item([R])], T0)], "h1", project="vault"), loop([rnd(1, [item([R])], T0)], "h2", project="other", repo=far),
                  loop([rnd(1, [item([R])], T0)], "h3", project="other", worktree=far + "/.claude/" + "worktrees/x"),
                  loop([rnd(1, [item([R])], T0)], "h4", project="?"),
                  # entries the registry's `repos` does not list, by name, by path and by glob
                  loop([rnd(1, [item([R])], T0)], "h5", project="attic"), loop([rnd(1, [item([R])], T0)], "h6", project="x", repo="/srv/work/attic"),
                  loop([rnd(1, [item([R])], T0)], "h7", project="x", repo="/srv/work/sealed/thing/.claude/" + "worktrees/y"),
                  loop([rnd(1, [item([R])], T0)], "h8", project="x", repo="/srv/work/a/b/thing")]
        # a glob's repo in a tilde spelling, a folder above confidential checkouts, and no project at all
        closed = (TILDE + "/sealed/a", "sealed", TILDE + "/sealed", "/srv/x/projects/org", "/srv/work/sealed", "~", "projects", TILDE,
                  str(self.projects), "/srv/x/projects")
        call = ("s-ok", "reviewer", "", 2, "2026-12-20T10:00:00Z", "2026-12-20T10:10:00Z")
        self.write([loop([rnd(1, [item([R])], T0)], "ok"), *hidden],
                   calls=[call, (*call[:3], 40, call[4], "2026-12-20T12:10:00Z", "vault"), (*call[:3], 40, *call[4:], "(confidential)"),
                          *((*call[:3], 40, *call[4:], p) for p in ("org/vault/docs", "x/org/vault/sub", "/srv/x/projects/org/vault/sub", "sealed/a/b", *closed))])
        with open(self.logs / "build-review.jsonl", "a") as f:
            f.write('{"project": "shop", "project": "vault", "rounds": []}\n')
            f.write('{"kind": "diverge", "project": "thing", "branch": "b"}\n{"kind": "diverge", "project": "shop", "branch": "b"}\n')
        d, s = self.read()
        self.assertEqual((d["looks"], d["left_out"]["fenced"]), (1, 26))
        self.assertEqual((s["build", "reviewer", "claude"]["usd"], s["build", "reviewer", "claude"]["minutes"]), (2, 10))
        self.assertNotIn("vault", self.call("--json").stdout)

    def test_the_fence_leaves_an_open_project_open(self):
        self.registry({"quiet": {"confidential": True, "repos": ["shop/till", "sealed/*"]}})
        call = ("s-ok", "reviewer", "", 2, "2026-12-20T10:00:00Z", "2026-12-20T10:10:00Z")
        # `shop` is a repo of its own, though a confidential one lies under it; a call row's bare name is its whole key
        self.write([loop([rnd(1, [item([R])], T0)], "ok"), loop([rnd(1, [], T0)], "new", project="fresh", repo="/srv/x/projects/fresh")],
                   calls=[call, (*call, "shop/docs"), (*call, "fresh"), (*call, TILDE + "/shop")])
        d, s = self.read()
        self.assertEqual((d["looks"], d["left_out"]["fenced"], s["build", "reviewer", "claude"]["usd"]), (2, 0, 8))

    def test_a_path_no_filesystem_holds_is_fenced_whatever_realpath_says(self):
        self.registry({"quiet": {"confidential": True, "repos": ["org/vault"]}})
        code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import readerscore as rs\n"
                "sys.path.insert(0, sys.argv[2]); import common; f = rs.Fence(common)\n"
                "os.path.realpath = lambda p, **k: p   # Apple's 3.9.6 lets both by\n"
                "print([f.names_open(('shop', p, None)) for p in ('/srv/\\0', '/srv/\\ud800/x', '/srv/shop')])")
        p = subprocess.run([sys.executable, "-c", code, str(BR.parent), str(ROOT / "modules/regatta/hooks")], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.stdout.strip(), "[False, False, True]", p.stderr)

    def test_a_registry_that_does_not_read_refuses_the_whole_read(self):
        self.write([loop([rnd(1, [item([R])], T0)])])
        self.registry({"quiet": {"confidential": True, "repos": "org/vault"}})
        p = self.call(rc=3)
        self.assertEqual(p.stdout, "")
        self.assertIn("nothing read", p.stderr)

    def test_an_overlay_with_no_registry_refuses_and_a_plain_host_reads(self):
        self.assertIn("\ndef overlay_installed(", (ROOT / "modules/regatta/hooks/common.py").read_text())   # the name asked for
        core = {"read_registry": lambda: (None, False)}
        with self.assertRaises(rs.Refused):
            rs.Fence(types.SimpleNamespace(**core, overlay_installed=lambda: True))
        for more in ({"overlay_installed": lambda: False}, {}):   # a core from before the name has none
            self.assertTrue(rs.Fence(types.SimpleNamespace(**core, **more)).takes('{"project": "shop"}'))

    def test_reference_builders_tracks_builder_family_under_cross_vendor_review(self):
        ag = [dict(x, cli="antigravity") for x in BOTH]
        loops, gates = [], []
        # 32 clean Codex builds reviewed by Antigravity, all audited clean at /finish
        for i in range(32):
            b = "cx%d" % i
            at_fin = T0 + 100 + i
            loops.append(dict(loop([rnd(1, [], T0 + i, readers=ag)], b, session="s-" + b), agent="codex"))
            loops.append(loop([rnd(1, [], at_fin)], b, session="f-" + b, phase="finish"))
            gates.append({"project": "shop", "branch": b, "phase": "finish", "audit": True, "merge_id": "%s@%d" % (b, at_fin),
                          "ts": "2026-12-23T12:00:00+0000", "items": []})
        # 5 Antigravity builds also reviewed by Antigravity, one with an S1 at /finish
        for i in range(5):
            b = "ag%d" % i
            at_fin = T0 + 300 + i
            row = [item([R], "S1", "A")] if i == 0 else []
            loops.append(dict(loop([rnd(1, [], T0 + 200 + i, readers=ag)], b, session="s-" + b), agent="antigravity"))
            loops.append(loop([rnd(1, row, at_fin)], b, session="f-" + b, phase="finish"))
            gates.append({"project": "shop", "branch": b, "phase": "finish", "audit": True, "merge_id": "%s@%d" % (b, at_fin),
                          "ts": "2026-12-23T12:00:00+0000", "items": []})
        self.write(loops, gates)
        d, _ = self.read()
        (ref_ag,) = d["reference"]
        self.assertEqual(ref_ag["arm"], "antigravity")
        self.assertEqual(ref_ag["builders"], ["antigravity", "codex"])
        self.assertIsNone(ref_ag["builder"])
        by_b = {r["builder"]: r for r in d["reference_builders"]}
        self.assertEqual((by_b["codex"]["audited"], by_b["codex"]["audited_s1"], by_b["codex"]["verdict"]),
                         (32, 0, "credit"))
        self.assertEqual((by_b["antigravity"]["audited"], by_b["antigravity"]["audited_s1"], by_b["antigravity"]["verdict"]),
                         (5, 1, "thin"))

    def test_the_verbs_own_refusals(self):
        self.write([])
        self.call("--utility", rc=2)
        self.call("--replay", str(self.t / "none.json"), rc=2)
        (self.t / "bytes.json").write_bytes(b"\xff{")
        (self.t / "empty.json").write_bytes(b"")
        for name in ("bytes.json", "empty.json"):
            self.assertIn("replay file does not read", self.call("--replay", str(self.t / name), rc=2).stderr)
        p = subprocess.run([sys.executable, str(BR), "compare", "--replay", "x"], env=self.env, capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
