#!/usr/bin/env python3
"""A login whose usage answer lacks its week may still be refused by the last week it read (unread-primary-over-bar):
bin/account's live picks, a ship's pick and `limits`, through the real CLI with a stand-in `claude` and a fixed clock (ACCOUNT_NOW). Every
case makes its own scratch home and config dir; no network, no live state.

    python3 modules/lighthouse/tests/last_reading.py     (tests/last_reading.sh runs it)
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ACCOUNT = ROOT / "modules/lighthouse/bin/account"
NOW = 1800000000
H = 3600
MIN = 60
ADDRESS = "main" + "@example.com"
# get_usage's answer on <dir>/stub-usage, a JSON `rate_limits` or null (every window null); with no such file, no answer.
# <dir>/later: another probe's record, cached while this one runs. <dir>/dead: it names no plan, as a login the server no
# longer takes (`auth status` still says logged in)
STUB = r'''#!/bin/sh
dir="${CLAUDE_CONFIG_DIR:-$STUB_HOME/.claude}"
[ "$1" = auth ] && { echo '{"loggedIn": true, "authMethod": "claude.ai", "email": "ADDRESS"}'; exit 0; }
cat > /dev/null
[ -f "$dir/later" ] && cp "$dir/later" "$dir/usage-probe.json"
plan='"max"'; [ -f "$dir/dead" ] && plan=null
[ -f "$dir/stub-usage" ] || exit 1
echo "{\"type\":\"control_response\",\"response\":{\"subtype\":\"success\",\"request_id\":\"u1\",\"response\":{\"subscription_type\":$plan,\"rate_limits\":$(cat "$dir/stub-usage")}}}"
'''.replace("ADDRESS", ADDRESS)


def window(percent, resets):
    return {"utilization": percent, "resets_at": resets}


class LastReading(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name).resolve() / "h"
        config = self.home / "config"
        for d in ("config/lighthouse", "config/regatta", "projects"):
            (self.home / d).mkdir(parents=True)
        (config / "home").write_text(str(ROOT) + "\n")
        (config / "regatta/log-dir").write_text(f"{self.home}/logs\n")
        (config / "regatta/projects").write_text(f"{self.home}/projects\n")
        (config / "lighthouse/drain").write_text("*:mode=off\n")
        stub = self.home / "claude"
        stub.write_text(STUB)
        stub.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "ANTHROPIC", "DISPATCH", "REGATTA", "ACCOUNT", "CODEX", "GEMINI", "DRAIN",
                                         "TENANTS", "WEEKLY", "AUTOFINISH", "SSH_"))}
        self.env.update(HOME=str(self.home), STUB_HOME=str(self.home),
                        REGATTA_CONFIG=str(config), ACCOUNTS_FILE=str(self.home / "accounts.json"),
                        ACCOUNT_LOGINS=str(self.home / "logins.json"), ACCOUNT_CLAUDE=str(stub), ACCOUNT_SETTLE="0",
                        CLAUDE_REPOS_JSON=str(self.home / "repos.json"), REGATTA_CLAUDE_HOST="0", DRAIN_HOST="host-a",
                        **{"ACCOUNT_" + x.upper(): str(self.home / ("no-" + x)) for x in ("security", "orca", "agy", "code")})
        (self.home / "logins.json").write_text('{"logins": {}}')
        (self.home / "repos.json").write_text('{"repos": {}}')
        self.rows, self.tenants = [], {}

    def row(self, label, week_max=40, **keys):
        home = self.home / (".claude" if keys.get("primary") else "." + label)
        home.mkdir()
        (self.home if keys.get("primary") else home).joinpath(".claude.json").write_text(
            json.dumps({"oauthAccount": {"accountUuid": "u-" + label, "emailAddress": label + "@example.com"}}))
        (home / ".credentials.json").write_text('{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}')
        rules = {"week_soft_max": week_max, "week_hard_max": week_max, "window_soft_max": 80, "window_hard_max": 90}
        rules.update(keys.pop("rules", {}))
        self.rows.append(dict(keys, label=label, provider="claude", home=str(home), rules=rules))
        (self.home / "accounts.json").write_text(json.dumps({"accounts": self.rows, "tenants": self.tenants}))
        return home

    def answer(self, home, week=None, five=None, five_h=3, **extra):
        """What HOME's next probe is told; with neither figure, a success whose every figure is null."""
        said = {k: window(v, NOW + h * H) for k, v, h in (("seven_day", week, 60), ("five_hour", five, five_h)) if v is not None}
        (home / "stub-usage").write_text(json.dumps(dict(said, **extra) if said or extra else None))

    def account(self, *args, at=0):
        r = subprocess.run([sys.executable, str(ACCOUNT), *args, "--json"], capture_output=True, text=True, timeout=120,
                           env=dict(self.env, ACCOUNT_NOW=str(NOW + at)), cwd=str(self.home))
        self.assertIn(r.returncode, (0, 3), r.stderr)
        return json.loads(r.stdout)

    def read(self, home, week, five=10, at=0):
        """HOME's record of a probe AT that read WEEK, as account writes it (a CLI call costs a quarter of a second)."""
        label = next(r["label"] for r in self.rows if r["home"] == str(home))
        lim = {"plan": "max", "locked": [], "fable": None, "kinds": [], "seven_day": week, "seven_day_resets": NOW + 60 * H,
               "five_hour": five, "five_hour_resets": NOW + 3 * H, "fable_week": None, "fable_week_resets": None, "extra_usage": None}
        (home / "usage-probe.json").write_text(json.dumps({"at": NOW + at, "limits": lim, "from": NOW + at, "account": "u-" + label}))

    def ship(self, label):
        """Ship s1, pinned to LABEL."""
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude/account-ships.json").write_text(json.dumps({"s1": {"label": label, "at": NOW}}))

    def why(self, got, label):
        self.assertIsNone(got["account"], got)
        return dict(got["skipped"])[label]

    def cached(self, home):
        return json.loads((home / "usage-probe.json").read_text())

    def unread(self, *road, label="main", at=0):
        got = self.account(*road, at=at)
        self.assertEqual((got["account"], str(got.get("reason")).split(": ")[-1].split(" — ")[0]), (label, "limits unknown"), got)

    # ---- a blank answer: every window null ---------------------------------------------------------------

    def test_a_blank_answer_leaves_a_spent_primary_refused(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        self.answer(main)
        for road in (("pick",), ("pick", "--ship", "s1"), ("pick", "--cached"), ("pick", "--overdraw")):
            why = self.why(self.account(*road, at=14 * MIN), "main")
            self.assertIn("week 97% ≥ 40% (week hard ceiling); resets ", why, road)
            self.assertTrue(why.endswith(" (last read 14 min ago)"), why)
        lim = self.account("limits", "main", at=14 * MIN)[0]
        self.assertEqual((lim["eligible"], lim["why"], lim["limits"]["seven_day"]), (False, why, None))
        c = self.cached(main)
        self.assertEqual((c["at"], c["from"], c["limits"]["seven_day"]), (NOW + 14 * MIN, NOW + 14 * MIN, None), "the answer is the reading")
        self.assertEqual(c["limits"]["last_week"], {"seven_day": 97, "seven_day_resets": NOW + 60 * H, "at": NOW})

    def test_blank_after_blank_carries_the_week_for_twelve_hours(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        self.answer(main)
        for h in (1, 6, 11):
            why = self.why(self.account("pick", at=h * H), "main")
        self.assertTrue(why.endswith("(last read 11 h ago)"), why)
        self.unread("pick", "--cached", at=13 * H)   # the note is still in the record, and no longer judged
        self.unread("pick", at=13 * H)
        self.assertNotIn("last_week", self.cached(main)["limits"])

    def test_the_weeks_reset_ends_the_note_sooner(self):
        main = self.row("main", primary=True)
        self.read(main, 97, at=55 * H)
        self.answer(main)
        self.assertIn("week 97%", self.why(self.account("pick", at=59 * H), "main"))
        self.unread("pick", "--cached", at=61 * H)

    def test_the_note_is_paced_at_its_own_time(self):
        main = self.row("main", primary=True, rules={"week_soft_max": 40, "week_hard_max": 90})
        self.read(main, 70)   # 64% of the week had gone when it was read, 71% has 11 h later
        self.answer(main)
        self.assertIn("week 70% ≥ 40% (week ceiling)", self.why(self.account("pick", at=11 * H), "main"))

    def test_an_answer_with_a_week_ends_the_note(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        self.answer(main)
        self.account("limits", "main", at=H)
        self.read(main, 20, at=2 * H)
        self.assertNotIn("last_week", self.cached(main)["limits"])
        self.answer(main)
        self.unread("pick", at=3 * H)

    def test_a_week_with_no_reset_is_not_kept(self):
        main = self.row("main", primary=True)
        self.answer(main, seven_day=window(97, None), five_hour=window(10, NOW + H))
        self.assertIsNone(self.account("pick")["account"])
        self.answer(main)
        self.unread("pick", at=H)
        self.unread("pick", at=60 * 24 * H)

    def test_a_ship_pinned_to_a_spent_primary_waits(self):
        main = self.row("main", primary=True)
        self.read(main, 10)
        self.assertEqual(self.account("pick", "--ship", "s1")["account"], "main")
        self.read(main, 97, at=5 * MIN)
        self.answer(main)
        self.assertIn("stays on main and waits: week 97% ≥ 40%", self.why(self.account("pick", "--ship", "s1", at=20 * MIN), "main"))

    def test_a_tenants_own_login_over_its_bar_waits(self):
        lab, repo = self.tenant()
        self.answer(lab)
        for road in (("pick",), ("pick", "--ship", "s1")):
            self.unread(*road, *repo, label="lab")
        self.read(lab, 80, at=5 * MIN)
        self.answer(lab)
        for road in (("pick",), ("pick", "--ship", "s1")):
            self.assertIn("week 80% ≥ 40%", self.why(self.account(*road, *repo, at=20 * MIN), "lab"), road)

    # ---- the note refuses only ---------------------------------------------------------------------------

    def test_a_blank_non_primary_stays_skipped(self):
        spare = self.row("spare")
        self.read(spare, 20)
        self.answer(spare)
        for h in (1, 2, 61, 62):
            for road in (("pick",), ("pick", "--cached")):
                self.assertEqual(self.why(self.account(*road, at=h * H), "spare"), "limits unknown (no window figures)", h)

    def test_a_dead_login_marked_logged_out_is_never_picked(self):
        spare = self.row("spare")
        self.read(spare, 20)
        self.answer(spare)
        (spare / "dead").write_text("")
        for h in (1, 2, 3):
            (spare / "logged-out.json").write_text(json.dumps({"at": NOW, "label": "spare"}))
            self.assertEqual(self.why(self.account("pick", at=h * H), "spare"), "limits unknown (no window figures)")
        self.assertIsNone(self.account("limits", "spare", at=4 * H)[0]["limits"]["plan"])

    def test_an_unread_primary_under_its_bar_runs_as_before(self):
        main = self.row("main", primary=True)
        for road in (("pick",), ("pick", "--ship", "s1")):
            self.unread(*road)   # no answer, no record
        self.read(main, 20)
        self.answer(main)
        for road in (("pick",), ("pick", "--ship", "s1"), ("pick", "--cached")):
            self.unread(*road, at=H)

    def test_no_answer_is_judged_by_the_record_as_before(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        self.assertRegex(self.why(self.account("pick", at=2 * H), "main"), r"^week 97% ≥ 40% \(week hard ceiling\); resets [^()]+$")

    def test_another_logins_week_is_not_carried(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        (main / "usage-probe.json").write_text(json.dumps(dict(self.cached(main), account="u-other")))
        self.answer(main)
        self.unread("pick", at=H)
        self.assertNotIn("last_week", self.cached(main)["limits"])

    # ---- the answer stays the reading in the rest ---------------------------------------------------------

    def test_a_new_5_hour_figure_is_paced_at_its_own_time(self):
        main = self.row("main", primary=True, rules={"window_soft_max": 80, "window_hard_max": 90})
        self.read(main, 20, five=85)
        self.answer(main, five=85, five_h=3.5)
        self.unread("pick", at=3 * H)
        self.assertEqual(self.cached(main)["at"], NOW + 3 * H)

    def test_a_new_5_hour_figure_frees_a_lock_written_before_it(self):
        main = self.row("main", primary=True)
        self.read(main, 20)
        (main / "exhaustion.jsonl").write_text(json.dumps({"at": NOW + H, "window": "five_hour", "used": 100,
                                                           "resets_at": NOW + 4 * H, "account": "u-main"}) + "\n")
        self.answer(main, five=5)
        self.assertIn("cooling down", self.why(self.account("pick", "--cached", at=2 * H), "main"))
        self.unread("pick", at=2 * H)

    def test_an_answer_begun_before_the_cached_one_never_replaces_it(self):
        main = self.row("main", primary=True)
        self.read(main, 97)
        first = self.cached(main)
        self.answer(main, five=5)
        self.account("limits", "main", at=2 * H)
        later = self.cached(main)
        for week in (30, None):   # begun an hour before the blank one, and ended after it
            (main / "usage-probe.json").write_text(json.dumps(first))
            (main / "later").write_text(json.dumps(later))
            self.answer(main, week=week, five=50)
            got = self.account("limits", "main", at=H)[0]
            c = self.cached(main)
            note = c["limits"].pop("last_week")
            self.assertEqual((note["seven_day"], note["at"]), (30, NOW + H) if week else (97, NOW), "the last week read")
            self.assertEqual(c, dict(later, limits={k: v for k, v in later["limits"].items() if k != "last_week"}), week)
        self.assertIn("week 97% ≥ 40%", got["why"])

    def test_a_slower_probes_week_is_noted_on_the_later_blank(self):
        main = self.row("main", primary=True)
        self.answer(main)
        self.account("limits", "main", at=2 * H)
        later = self.cached(main)
        (main / "usage-probe.json").unlink()
        (main / "later").write_text(json.dumps(later))
        self.answer(main, week=97, five=10)
        self.account("limits", "main", at=H)
        self.assertIn("(last read 1 h ago)", self.why(self.account("pick", "--cached", at=2 * H), "main"))
        read = json.loads(json.dumps(later))
        read["limits"].update(seven_day=20, seven_day_resets=NOW + 60 * H)
        (main / "later").write_text(json.dumps(read))
        (main / "usage-probe.json").unlink()
        self.account("limits", "main", at=H)
        self.assertEqual(self.cached(main), read, "a later answer with its own week keeps it")

    def test_an_answer_without_fable_is_no_fable_room(self):
        main = self.row("main", primary=True)
        fable = {"kind": "weekly_scoped", "percent": 5, "resets_at": NOW + 60 * H, "scope": {"model": {"display_name": "Fable"}}}
        self.answer(main, week=20, five=10, limits=[{"kind": "session"}, {"kind": "weekly_all"}, fable])
        self.assertEqual(self.account("pick", "--room", "fable")["account"], "main")
        self.answer(main)
        self.assertIn("Fable room unknown", self.why(self.account("pick", "--room", "fable", at=H), "main"))

    def test_doctor_counts_a_blank_answer_as_an_answer(self):
        main = self.row("main", primary=True)
        self.read(main, 20)
        self.answer(main)
        (self.home / "logins.json").write_text(json.dumps({"logins": {"main": {"email": ADDRESS, "macs": ["host-a"]}}}))
        for dead in (False, True):
            if dead:   # control: an answer that names no plan either is what a dead login says
                (main / "dead").write_text("")
            r = subprocess.run([sys.executable, str(ACCOUNT), "doctor"], capture_output=True, text=True, timeout=120,
                               env=dict(self.env, ACCOUNT_HOST="host-a", ACCOUNT_NOW=str(NOW + (2 if dead else 1) * H)), cwd=str(self.home))
            self.assertEqual("no answer to a live call" in r.stdout, dead, r.stdout + r.stderr)

    # ---- a week that reads beside a lost 5-hour figure ----------------------------------------------------

    def test_a_spent_week_refuses_though_the_5_hour_figure_is_lost(self):
        main = self.row("main", primary=True)
        self.answer(main, week=97)
        for road in (("pick",), ("pick", "--ship", "s1"), ("pick", "--cached")):
            self.assertRegex(self.why(self.account(*road), "main"), r"^week 97% ≥ 40% \(week hard ceiling\); resets [^()]+$")
        self.assertIn("week 97% ≥ 40%", self.account("limits", "main")[0]["why"])
        self.answer(main, week=20)
        self.unread("pick", at=5 * MIN)

    # ---- the bars judge does not hold ----------------------------------------------------------------------

    def tenant(self, **keys):
        self.tenants = {"acme": {"repos": ["acme-*"]}}
        return self.row("lab", tenant="acme", **keys), ("--repo", str(self.home / "projects/acme-one"))

    def test_a_week_under_the_overdraws_bar_runs_unread(self):
        lab, repo = self.tenant(rules={"week_hard_max": 99})
        self.row("main", primary=True)
        for blank in (False, True):   # the 5-hour figure lost, then the week too
            self.answer(lab, week=80)
            if blank:
                self.account("limits", "lab", at=H)
                self.answer(lab)
            at = 2 * H if blank else 0
            self.assertIn("week 80% ≥ 40% (week ceiling)", self.why(self.account("pick", *repo, at=at), "lab"))
            self.unread("pick", "--overdraw", *repo, label="lab", at=at)
        self.answer(lab, week=99.5)
        self.assertIn("week 99.5% ≥ 99%", self.why(self.account("pick", "--overdraw", *repo, at=3 * H), "lab"))

    def test_an_overdrawable_primary_under_that_bar_runs_unread(self):
        main = self.row("main", primary=True, rules={"week_hard_max": 99, "overdraw": True})
        self.read(main, 80)
        self.answer(main)
        self.assertIsNone(self.account("pick", at=H)["account"])
        self.unread("pick", "--overdraw", at=H)

    def test_a_week_under_the_drain_line_runs_unread(self):
        (self.home / "config/lighthouse/drain").write_text("*:mode=on\n")
        lab, repo = self.tenant(rules={"week_soft_max": 40, "week_hard_max": 75})
        self.read(lab, 80)
        self.answer(lab)
        self.assertIn("week 80% ≥ 75%", self.why(self.account("pick", *repo, at=10 * H), "lab"))
        self.read(lab, 80, at=57 * H)
        self.answer(lab)
        self.unread("pick", *repo, label="lab", at=58 * H)

    def test_the_lend_bar_refuses_an_unread_primary(self):
        self.tenants = {"acme": {"repos": ["acme-*"]}}
        main = self.row("main", primary=True, tenant="acme", week_max=90, rules={"week_lend_hard_max": 5})
        repo = ("--repo", str(self.home / "projects/app"))
        for at, week in ((0, 50), (2 * H, None)):   # the 5-hour figure lost, then the week too
            self.answer(main, week=week)
            for road in (("pick",), ("pick", "--ship", "s1")):
                self.assertIn("week 50% ≥ 5% (lend bar", self.why(self.account(*road, *repo, at=at), "main"), road)
            self.assertIn("week 50% ≥ 5% (lend bar", self.account("limits", "main", *repo, at=at)[0]["why"])

    def test_a_ship_pinned_past_the_lend_bar_moves_off_a_blank_primary_alone(self):
        self.tenants = {"acme": {"repos": ["acme-*"]}}
        lend = {"week_soft_max": 90, "week_hard_max": 90, "week_lend_hard_max": 5}
        main = self.row("main", primary=True, tenant="acme", rules=lend)
        spare = self.row("spare", rules=lend)
        road = ("pick", "--ship", "s1", "--repo", str(self.home / "projects/app"))
        self.read(main, 50)
        self.answer(main)
        self.answer(spare, week=2, five=10)
        self.ship("main")
        self.assertEqual(self.account(*road, at=H)["account"], "spare")
        self.read(spare, 50, at=2 * H)
        self.answer(spare)
        for week in (None, 2):   # a login that would not have run unread waits, as before the note, whatever the primary reads
            self.answer(main, week=week)
            self.ship("spare")
            self.assertIn("spare", self.why(self.account(*road, at=3 * H), "spare"))

    def test_an_overdraw_past_the_lend_bar_says_so(self):
        self.tenants = {"acme": {"repos": ["acme-*"]}}
        main = self.row("main", primary=True, tenant="acme",
                        rules={"week_soft_max": 40, "week_hard_max": 90, "week_lend_hard_max": 45, "overdraw": True})
        (self.home / "config/lighthouse/week-max").write_text("main:40\n")   # its own live line, which no overdraw lifts either
        self.read(main, 60)
        got = self.account("pick", "--cached", "--overdraw", "--repo", str(self.home / "projects/app"))
        self.assertIn("week 60% ≥ 45% (lend bar", self.why(got, "main"))


if __name__ == "__main__":
    unittest.main()
