#!/usr/bin/env python3
"""Core sheep.repo_teams resolution, three-reach fencing and mode contract (repo-sheep-team S1).
  python3 modules/regatta/tests/sheep_repo_team.py"""
import copy
import errno
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.TemporaryDirectory()
ROOT = Path(TMP.name)
CFG = ROOT / "cfg"
PROJ = ROOT / "projects"
CFG.mkdir()
PROJ.mkdir()
(CFG / "regatta").mkdir()
(CFG / "regatta/projects").write_text(str(PROJ) + "\n", encoding="utf-8")
GITCFG = ROOT / "gitconfig"
GITCFG.write_text("[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")
os.environ["REGATTA_CONFIG"] = str(CFG)
os.environ["GIT_CONFIG_GLOBAL"] = str(GITCFG)
os.environ["CLAUDE_REPOS_JSON"] = str(ROOT / "repos.json")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import common  # noqa: E402


def _git(*args):
    subprocess.run(["git", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class SheepRepoTeam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert str(common.CONFIG) == str(CFG) and str(common.PROJECTS) == str(PROJ)
        cls.crew, cls.sib, cls.z_un = PROJ / "crew", PROJ / "sib", PROJ / "z-unlisted"
        cls.gdir, cls.ext = PROJ / "grp/crew", ROOT / "ext-repo"
        cls.other_app, cls.app, cls.app_sub = PROJ / "other-app", PROJ / "app", PROJ / "app/sub"
        for d in (cls.crew, cls.sib, cls.z_un, cls.gdir, cls.ext, cls.other_app, cls.app, cls.app_sub):
            d.mkdir(parents=True, exist_ok=True)
            _git("init", "-q", str(d))
            (d / "doc.md").write_text("d\n", encoding="utf-8")
        _git("-C", str(cls.crew), "commit", "-q", "--allow-empty", "-m", "init")
        cls.crew_wt = PROJ / "crew-wt"
        _git("-C", str(cls.crew), "worktree", "add", "-q", "-b", "cw", str(cls.crew_wt))
        (cls.crew_wt / "doc.md").write_text("w\n", encoding="utf-8")
        cls.alias = PROJ / "crew-link"
        cls.alias.symlink_to(cls.crew, target_is_directory=True)
        cls.base = {
            "repos": {"crew": {"github": "acme/crew-gh"}, "sib": {}, "z-unlisted": {},
                      "grp/crew": {}, str(cls.ext): {}},
            "scopes": {"work": {
                "repos": ["crew", "sib", "z-*", "grp/crew", str(cls.ext)],
                "confidential": True,
                "sheep": {"publish": "pages", "team": "t-work",
                          "repo_teams": {"crew": "t-crew", "z-unlisted": "t-z", str(cls.ext): "t-ext"}},
            }},
        }

    def test_modes_membership_and_controls(self):
        self.assertEqual(common.scope_sheep(self.crew, reg=self.base, mode="document"),
                         {"publish": "pages", "team": "t-crew", "repo_team": True})
        self.assertEqual(common.scope_sheep(self.crew_wt, reg=self.base, mode="document"),
                         {"publish": "pages", "team": "t-crew", "repo_team": True})
        self.assertEqual(common.scope_sheep(self.z_un, reg=self.base, mode="document"),
                         {"publish": "pages", "team": "t-z", "repo_team": True})
        self.assertEqual(common.scope_sheep(self.ext, reg=self.base, mode="document"),
                         {"publish": "pages", "team": "t-ext", "repo_team": True})
        self.assertEqual(common.scope_sheep(self.sib, reg=self.base, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        self.assertIsNone(common.scope_sheep(self.crew, reg=self.base))
        self.assertEqual(common.scope_sheep(self.sib, reg=self.base), {"publish": "pages", "team": "t-work"})
        self.assertEqual(common.scope_sheep(self.crew, reg=self.base, mode="scope"),
                         {"publish": "pages", "team": "t-work"})
        self.assertIsNone(common.scope_sheep(self.crew, reg=self.base, mode="unknown"))
        # Entry equal to default still sets repo_team=True and is withheld from legacy callers
        eq = copy.deepcopy(self.base)
        eq["scopes"]["work"]["sheep"]["repo_teams"] = {"crew": "t-work"}
        self.assertEqual(common.scope_sheep(self.crew, reg=eq, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": True})
        self.assertIsNone(common.scope_sheep(self.crew, reg=eq))
        # Explicit literal member works without repos entry; unregistered glob folder stays fenced
        lit = {"repos": {}, "scopes": {"work": {
            "repos": ["crew", "z-*"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"crew": "t-crew", "z-unlisted": "t-z"}},
        }}}
        self.assertEqual(common.scope_sheep(self.crew, reg=lit, mode="document"),
                         {"publish": "pages", "team": "t-crew", "repo_team": True})
        self.assertIsNone(common.scope_sheep(self.z_un, reg=lit, mode="document"))

    def test_fences_status_missing_torn_and_aliases(self):
        st = copy.deepcopy(self.base)
        st["scopes"]["work"]["sheep"]["publish"] = "status"
        self.assertEqual(common.scope_sheep(self.crew, reg=st, mode="document"),
                         {"publish": "status", "team": "t-crew", "repo_team": True})
        self.assertEqual(common.scope_sheep(self.crew, reg=st, mode="scope"),
                         {"publish": "status", "team": "t-work"})
        self.assertEqual(common.scope_sessions(st["scopes"]["work"]), "status")
        no_blk = copy.deepcopy(self.base)
        del no_blk["scopes"]["work"]["sheep"]
        self.assertIsNone(common.scope_sheep(self.crew, reg=no_blk, mode="document"))
        self.assertEqual(common.sheep_repo_problems("work", no_blk["scopes"]["work"], no_blk), [])
        self.assertIsNone(common.scope_sheep(self.crew, reg=dict(self.base, guarded=["crew"]), mode="document"))
        # Torn input on disk or in snapshot
        (ROOT / "repos.json").write_text("{", encoding="utf-8")
        self.assertIsNone(common.scope_sheep(self.crew, mode="document"))
        self.assertIsNone(common.scope_sheep(self.crew, reg={"scopes": {"bad": {"confidential": True, "repos": 5}}}, mode="document"))
        # Two confidential takers
        two = copy.deepcopy(self.base)
        two["scopes"]["dup"] = {"repos": ["*"], "confidential": True}
        self.assertIsNone(common.scope_sheep(self.crew, reg=two, mode="document"))
        self.assertTrue(any("more than one confidential scope" in p
                            for p in common.sheep_repo_problems("work", two["scopes"]["work"], two)))
        # Alias disagreement vs agreement
        al = copy.deepcopy(self.base)
        al["repos"]["crew-link"] = {}
        al["scopes"]["work"]["repos"].append("crew-link")
        al["scopes"]["work"]["sheep"]["repo_teams"] = {"crew": "t-a", "crew-link": "t-b"}
        self.assertIsNone(common.scope_sheep(self.crew, reg=al, mode="document"))
        al["scopes"]["work"]["sheep"]["repo_teams"] = {"crew": "t-a", "crew-link": "t-a"}
        self.assertEqual(common.scope_sheep(self.crew, reg=al, mode="document"),
                         {"publish": "pages", "team": "t-a", "repo_team": True})

    def test_three_reaches_and_unchanged_sessions(self):
        # Reach 1: malformed map or unknown sheep field holds all page modes, leaves sessions unchanged
        for bad_sh in ({"publish": "all", "team": "t-work", "repo_teams": ["crew"]},
                       {"publish": "all", "team": "t-work", "repo_teams": None},
                       {"publish": "all", "team": "t-work", "repo_team": {"crew": "t-crew"}}):
            r = copy.deepcopy(self.base)
            r["scopes"]["work"]["sheep"] = bad_sh
            for t in (self.crew, self.sib):
                for m in (None, "document", "scope"):
                    self.assertIsNone(common.scope_sheep(t, reg=r, mode=m))
            self.assertEqual(common.scope_sessions(r["scopes"]["work"]), "all")
            self.assertIsNone(common.scope_sheep_problem(r["scopes"]["work"]))
            self.assertTrue(common.sheep_repo_problems("work", r["scopes"]["work"], r))
        # Reach 2: wrong entry meaning checkout holds crew alone; sibling stays on scope default
        for bad_k, bad_v in (("Crew", "t-c"), ("owner/crew", "t-c"), (str(self.crew), "t-c"),
                             ("crew.git", "t-c"), ("c*", "t-c"), ("https://github.com/acme/crew-gh.git", "t-c"),
                             ("crew", "bad slug"), ("crew", "--flag"), ("~" + "/projects/crew", "t-c"),
                             ("cre?", "t-c")):
            r = copy.deepcopy(self.base)
            r["scopes"]["work"]["sheep"] = {"publish": "all", "team": "t-work", "repo_teams": {bad_k: bad_v}}
            self.assertIsNone(common.scope_sheep(self.crew, reg=r, mode="document"), bad_k)
            self.assertIsNone(common.scope_sheep(self.crew, reg=r), bad_k)
            self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                             {"publish": "all", "team": "t-work", "repo_team": False}, bad_k)
            self.assertEqual(common.scope_sessions(r["scopes"]["work"]), "all")
        # Python 3.9 fnmatch reversed-range re.error fails closed
        r_re = copy.deepcopy(self.base)
        r_re["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work", "repo_teams": {"crew[b-a]": "t-c"}}
        with mock.patch.object(common.fnmatch, "fnmatchcase", side_effect=re.error("bad range")):
            self.assertIsNone(common.scope_sheep(self.crew, reg=r_re, mode="document"))
        # Bare last-part entry holds grp/crew alone; another scope's block (confidential or open) holds crew alone
        rl = copy.deepcopy(self.base)
        rl["repos"].pop("crew")
        rl["scopes"]["work"]["repos"].remove("crew")
        rl["scopes"]["work"]["sheep"]["repo_teams"] = {"crew": "t-c"}
        self.assertIsNone(common.scope_sheep(self.gdir, reg=rl, mode="document"))
        self.assertEqual(common.scope_sheep(self.sib, reg=rl, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        for conf_flag in (True, False):
            ro = copy.deepcopy(self.base)
            ro["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work"}
            ro["scopes"]["other"] = {"repos": ["sib"], "confidential": conf_flag,
                                     "sheep": {"publish": "pages", "team": "t-o", "repo_teams": {"crew": "t-x"}}}
            self.assertIsNone(common.scope_sheep(self.crew, reg=ro, mode="document"))
            self.assertEqual(common.scope_sheep(self.sib, reg=ro, mode="document") is not None, not conf_flag)
        # Reach 3: stray typo 'krew' leaves crew and sib on scope default and reports a fixed diagnostic
        rt = copy.deepcopy(self.base)
        rt["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work", "repo_teams": {"krew": "t-k"}}
        probs = common.sheep_repo_problems("work", rt["scopes"]["work"], rt)
        self.assertEqual(common.scope_sheep(self.crew, reg=rt, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        self.assertEqual(common.scope_sheep(self.sib, reg=rt, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        self.assertTrue(probs and all("krew" not in p for p in probs))
        # Real disk read through CLAUDE_REPOS_JSON
        (ROOT / "repos.json").write_text(json.dumps(self.base), encoding="utf-8")
        self.assertEqual(common.scope_sheep(self.crew, mode="document"),
                         {"publish": "pages", "team": "t-crew", "repo_team": True})

    def test_misplaced_registered_entry_and_origin_name(self):
        # A registered key that is no checkout of its own holds the pages it means, never the scope's Team
        dflt = {"publish": "pages", "team": "t-work", "repo_team": False}
        mono, mono_wt = PROJ / "mono", PROJ / "mono-wt"
        _git("init", "-q", str(mono))
        (mono / "pkg").mkdir()
        for f in ("doc.md", "pkg/a.md"):
            (mono / f).write_text("m\n", encoding="utf-8")
        _git("-C", str(mono), "add", "-A")
        _git("-C", str(mono), "commit", "-q", "-m", "init")
        _git("-C", str(mono), "worktree", "add", "-q", "-b", "mw", str(mono_wt))
        r = {"repos": {k: {} for k in ("crew", "crew-wt", "sib", "mono", "mono/pkg")}, "scopes": {"work": {
            "repos": ["*"], "confidential": True, "sheep": {"publish": "pages", "team": "t-work"}}}}
        held, free = {}, {}
        held["crew-wt"], free["crew-wt"] = (self.crew / "doc.md", self.crew_wt / "doc.md"), (self.sib, mono)
        held["mono/pkg"], free["mono/pkg"] = ((mono / "pkg/a.md", mono_wt / "pkg/a.md"),
                                              (mono / "doc.md", mono_wt / "doc.md", self.crew))
        if (PROJ / "CREW").exists():   # a case-folding disk: two registered spellings of one folder
            r["repos"]["CREW"] = {}
            held["CREW"], free["CREW"] = (self.crew / "doc.md",), (self.sib,)
        for key, files in held.items():
            r["scopes"]["work"]["sheep"]["repo_teams"] = {key: "t-x"}
            for f in files:
                self.assertIsNone(common.scope_sheep(f, reg=r, mode="document"), (key, f))
                self.assertIsNone(common.scope_sheep(f, reg=r), (key, f))
            for f in free[key]:
                self.assertEqual(common.scope_sheep(f, reg=r, mode="document"), dflt, (key, f))
        # The checkout's configured GitHub origin is one of its names, with or without a registry entry
        widget = PROJ / "wd"
        _git("init", "-q", str(widget))
        _git("-C", str(widget), "remote", "add", "origin", "https://github.com/acme/widget.git")
        for repos in ({"wd": {}, "sib": {}}, {"sib": {}}):
            r_o = {"repos": repos, "scopes": {"work": {"repos": ["wd", "sib"], "confidential": True, "sheep": {
                "publish": "pages", "team": "t-work", "repo_teams": {"acme/widget": "t-x"}}}}}
            self.assertIsNone(common.scope_sheep(widget, reg=r_o, mode="document"))
            self.assertEqual(common.scope_sheep(self.sib, reg=r_o, mode="document"), dflt)

    def test_root_subfolder_and_unreadable_folder_reach(self):
        with mock.patch.object(common.os.path, "samefile", return_value=False), \
                mock.patch.object(common.os.path, "realpath", side_effect=os.fspath):
            for page, held in (("/pkg/a.md", True), ("/linked/pkg/a.md", True),
                               ("/doc.md", False), ("/linked/doc.md", False)):
                self.assertEqual(common._sheep_misplaced("/pkg", "/", {"/", "/linked"}, page), held, page)
        reg = {"repos": {"crew": {}, "sib": {}, "other-app": {}}, "scopes": {
            "work": {"repos": ["crew", "sib"], "confidential": True,
                     "sheep": {"publish": "pages", "team": "t-work"}},
            "other": {"repos": ["other-app"], "confidential": True,
                      "sheep": {"publish": "pages", "team": "t-other", "repo_teams": {"other-app": "t-x"}}},
        }}
        samefile = common.os.path.samefile
        for fault in (UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogate"),
                      OSError(errno.EACCES, "unreadable"), OSError(errno.ELOOP, "loop")):
            def unreadable(folder, tree):
                if folder == str(self.other_app):
                    raise fault
                return samefile(folder, tree)
            with mock.patch.object(common.os.path, "samefile", side_effect=unreadable):
                for page in (self.crew, self.sib):
                    self.assertEqual(common.scope_sheep(page, reg=reg, mode="document"),
                                     {"publish": "pages", "team": "t-work", "repo_team": False}, type(fault).__name__)

    def test_a_registered_key_that_does_not_read_holds_every_page(self):
        bad = "crew\ud800"
        reg = {"repos": {"crew": {}, "sib": {}, bad: {}}, "scopes": {"work": {
            "repos": ["crew", "sib", bad], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {bad: "t-x"}}}}}
        real = os.path.realpath

        def swallowing(path, *args, **kwargs):   # Apple's 3.9.6 returns the text where a newer Python raises
            try:
                return real(path, *args, **kwargs)
            except ValueError:
                return os.fspath(path)
        for page in (self.crew, self.sib):
            self.assertIsNone(common.scope_sheep(page, reg=reg, mode="document"))
            with mock.patch.object(common.os.path, "realpath", side_effect=swallowing):
                self.assertIsNone(common.scope_sheep(page, reg=reg, mode="document"))

    def test_a_local_origin_names_its_last_part_alone(self):
        widget = PROJ / "origin-local"
        _git("init", "-q", str(widget))

        def team(glob):
            reg = {"repos": {"origin-local": {}}, "scopes": {"work": {
                "repos": ["origin-local"], "confidential": True,
                "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {glob: "t-x"}}}}}
            return (common.scope_sheep(widget, reg=reg, mode="document") or {}).get("team")
        for address in ("/srv/mirrors/thing.git", "/srv/mirrors/thing/.git", "file:///srv/mirrors/thing.git/",
                        "../mirrors/thing.git", "mirrors/thing"):
            _git("-C", str(widget), "config", "remote.origin.url", address)
            self.assertEqual(team("*mirrors*"), "t-work", address)
            self.assertIsNone(team("*thing*"), address)
            self.assertIsNone(team("mirrors/thing"), address)
        _git("-C", str(widget), "config", "remote.origin.url", "https://gitlab.example.org/group/sub/thing.git")
        self.assertIsNone(team("*group/*"))   # a nested address is the repository's own name, whole

    def test_origin_spellings_and_failed_reads(self):
        widget = PROJ / "origin-widget"
        _git("init", "-q", str(widget))
        reg = {"repos": {"origin-widget": {}, "sib": {}}, "scopes": {"work": {
            "repos": ["origin-widget", "sib"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"acme/widget": "t-x"}},
        }}}
        for address in ("https://github.com/acme/widget.git", "gh-alias:acme/widget.git", "gh:acme/widget",
                        "ssh://github.com:2222/acme/widget.git", "https://GitHub.com/acme/widget.git"):
            _git("-C", str(widget), "config", "remote.origin.url", address)
            for registered in (True, False):
                r = copy.deepcopy(reg)
                if not registered:
                    del r["repos"]["origin-widget"]
                self.assertIsNone(common.scope_sheep(widget, reg=r, mode="document"), (address, registered))
                self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                                 {"publish": "pages", "team": "t-work", "repo_team": False})
        _git("-C", str(widget), "config", "--unset", "remote.origin.url")
        self.assertEqual(common.scope_sheep(widget, reg=reg, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})   # exit 1: no origin
        run = common.subprocess.run
        for failure in (128, -15, OSError("unreadable"), subprocess.TimeoutExpired("git", 30)):
            def origin_unread(argv, *args, **kwargs):
                # the resolver hands git the resolved folder, and a Mac's temp folder is a link
                if argv[1:] == ["-C", os.path.realpath(widget), "config", "--get", "remote.origin.url"]:
                    if isinstance(failure, Exception):
                        raise failure
                    return subprocess.CompletedProcess(argv, failure, b"", b"private diagnostic")
                return run(argv, *args, **kwargs)
            with mock.patch.object(common.subprocess, "run", side_effect=origin_unread):
                self.assertIsNone(common.scope_sheep(widget, reg=reg, mode="document"), repr(failure))
                self.assertEqual(common.scope_sheep(self.sib, reg=reg, mode="document"),
                                 {"publish": "pages", "team": "t-work", "repo_team": False})

    def test_globs_nested_repos_and_unreadable_scopes(self):
        # F2: absolute and tilde globs traversing a symlinked prefix fail closed on crew and spare sib
        udir = ROOT / "u-dir"
        udir.mkdir(exist_ok=True)
        link_proj = udir / "projects"
        link_proj.symlink_to(PROJ, target_is_directory=True)
        with mock.patch.dict(os.environ, {"HOME": str(udir)}):
            for pat in (f"{link_proj}/c*", "~" + "/projects/c*"):
                r = copy.deepcopy(self.base)
                r["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work", "repo_teams": {pat: "t-c"}}
                self.assertIsNone(common.scope_sheep(self.crew, reg=r, mode="document"), pat)
                self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                                 {"publish": "pages", "team": "t-work", "repo_team": False}, pat)
        # F3: relative globs do not match parent directories above PROJECTS
        r_rel = copy.deepcopy(self.base)
        r_rel["repos"]["other-app"] = {}
        r_rel["scopes"]["other"] = {"repos": ["other-app"], "confidential": True,
                                    "sheep": {"publish": "pages", "team": "t-other"}}
        for pat, crew_want in (("*c*", None), ("*/crew", None),
                               ("*pro*", {"publish": "pages", "team": "t-work", "repo_team": False}),
                               ("*projects*", {"publish": "pages", "team": "t-work", "repo_team": False})):
            r = copy.deepcopy(r_rel)
            r["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work", "repo_teams": {pat: "t-c"}}
            self.assertEqual(common.scope_sheep(self.crew, reg=r, mode="document"), crew_want, pat)
            self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, pat)
            self.assertEqual(common.scope_sheep(self.other_app, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-other", "repo_team": False}, pat)
        # F6: faulty entry for nested registered repo app/sub does not fence parent repo app
        r_nest = {
            "repos": {"app": {}, "app/sub": {}},
            "scopes": {"work": {"repos": ["app", "app/sub"], "confidential": True,
                                "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"app/sub": "t-sub"}}}},
        }
        self.assertEqual(common.scope_sheep(self.app, reg=r_nest, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        self.assertEqual(common.scope_sheep(self.app_sub, reg=r_nest, mode="document"),
                         {"publish": "pages", "team": "t-sub", "repo_team": True})
        r_nest["scopes"]["work"]["sheep"]["repo_teams"] = {"app/sub": "bad slug"}
        self.assertEqual(common.scope_sheep(self.app, reg=r_nest, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        self.assertIsNone(common.scope_sheep(self.app_sub, reg=r_nest, mode="document"))
        r_open_sub = {
            "repos": {"app": {}, "app/sub": {}},
            "scopes": {
                "work": {"repos": ["app"], "confidential": True,
                         "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"app/sub": "t-sub"}}},
                "pub": {"repos": ["app/sub"]},
            },
        }
        self.assertEqual(common.scope_sheep(self.app, reg=r_open_sub, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        # F5: symlink loop, NUL-byte key and Python 3.9 re.error in another scope never crash or leak
        loop_a, loop_b = ROOT / "loop-a", ROOT / "loop-b"
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)
        loop_key = str(loop_a / "beta-secret")
        for bad_entry in (loop_key, "/srv/beta-secret\x00key"):
            r_bad = copy.deepcopy(self.base)
            r_bad["scopes"]["beta"] = {"repos": [bad_entry], "confidential": True}
            probs = common.sheep_repo_problems("work", r_bad["scopes"]["work"], r_bad)
            self.assertTrue(probs and all("beta-secret" not in p for p in probs), bad_entry)
        # Healthy work with no repo_teams stays granted when beta has a symlink-loop key in repos and beta.repo_teams
        r_loop_beta = {
            "repos": {"crew": {}, "other-app": {}, loop_key: {}},
            "scopes": {
                "work": {"repos": ["crew"], "confidential": True, "sheep": {"publish": "pages", "team": "t-work"}},
                "beta": {"repos": ["other-app"], "confidential": True,
                         "sheep": {"publish": "pages", "team": "t-b", "repo_teams": {loop_key: "t-x"}}},
            },
        }
        self.assertEqual(common.scope_sheep(self.crew, reg=r_loop_beta, mode="document"),
                         {"publish": "pages", "team": "t-work", "repo_team": False})
        r_re = copy.deepcopy(self.base)
        r_re["scopes"]["beta"] = {"repos": ["x[b-a]"], "confidential": True}
        orig_fn = common.fnmatch.fnmatchcase
        def _boom(name, pat):
            if "[b-a]" in pat:
                raise re.error("bad range")
            return orig_fn(name, pat)
        with mock.patch.object(common.fnmatch, "fnmatchcase", side_effect=_boom):
            probs = common.sheep_repo_problems("work", r_re["scopes"]["work"], r_re)
            self.assertTrue(probs)
            self.assertIsNone(common.scope_sheep(self.crew, reg=r_re, mode="document"))

    def test_review_s2_fencing_and_problems_fail_closed(self):
        # Items 1 & 6: malformed repos on any confidential scope (other or own) marks membership unverifiable
        for bad_repos in ("crew", 5, ["other-app", 123]):
            r = copy.deepcopy(self.base)
            r["scopes"]["beta"] = {"repos": bad_repos, "confidential": True}
            probs = common.sheep_repo_problems("work", r["scopes"]["work"], r)
            self.assertTrue(any("could not be verified" in p for p in probs), repr(bad_repos))
        r_own = copy.deepcopy(self.base)
        r_own["scopes"]["work"]["repos"] = ["crew", 5]
        probs = common.sheep_repo_problems("work", r_own["scopes"]["work"], r_own)
        self.assertTrue(any("could not be verified" in p for p in probs)
                        and not any("not a registered member" in p for p in probs))
        # Item 7: reg=None reads CLAUDE_REPOS_JSON (duplicate taker, valid glob member, torn/missing file);
        # malformed reg/scopes/repos fail closed when repo_teams is nonempty, while empty repo_teams passes
        reg_path = ROOT / "repos.json"
        r_dup = copy.deepcopy(self.base)
        r_dup["scopes"]["dup"] = {"repos": ["*"], "confidential": True}
        reg_path.write_text(json.dumps(r_dup), encoding="utf-8")
        self.assertTrue(any("more than one confidential scope" in p
                            for p in common.sheep_repo_problems("work", r_dup["scopes"]["work"])))
        r_glob = {"repos": {"z-unlisted": {}}, "scopes": {"work": {
            "repos": ["z-*"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {"z-unlisted": "t-z"}},
        }}}
        reg_path.write_text(json.dumps(r_glob), encoding="utf-8")
        self.assertEqual(common.sheep_repo_problems("work", r_glob["scopes"]["work"]), [])
        reg_path.write_text("{", encoding="utf-8")
        self.assertTrue(any("could not be verified" in p
                            for p in common.sheep_repo_problems("work", r_glob["scopes"]["work"])))
        reg_path.unlink()
        self.assertTrue(any("could not be verified" in p
                            for p in common.sheep_repo_problems("work", r_glob["scopes"]["work"])))
        for bad_reg in ("broken", {"repos": {"crew": {}}, "scopes": "broken"}, {"repos": [], "scopes": {}}):
            probs = common.sheep_repo_problems("work", self.base["scopes"]["work"], bad_reg)
            self.assertTrue(any("could not be verified" in p for p in probs), repr(bad_reg))
        empty_rt = {"repos": ["crew"], "confidential": True,
                    "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {}}}
        self.assertEqual(common.sheep_repo_problems("work", empty_rt, "broken"), [])
        # Item 2: whitespace-only registered key is fenced and never returns unvalidated values
        ws = PROJ / " "
        ws.mkdir(exist_ok=True)
        _git("init", "-q", str(ws))
        for bad_val in ("bad slug / --flag", 123, None, ["x"], "t-valid"):
            r_ws = {"repos": {" ": {}, "sib": {}}, "scopes": {"work": {
                "repos": [" ", "sib"], "confidential": True,
                "sheep": {"publish": "pages", "team": "t-work", "repo_teams": {" ": bad_val}},
            }}}
            self.assertIsNone(common.scope_sheep(ws, reg=r_ws, mode="document"), repr(bad_val))
            self.assertEqual(common.scope_sheep(self.sib, reg=r_ws, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, repr(bad_val))
        # Item 5: faulty repo_teams entry naming a linked worktree fences checkout and worktree, spares sibling
        for wt_key in (str(self.crew_wt), "crew-wt", "Crew-Wt", f"{PROJ}/crew-w*", "crew-w*"):
            r_wt = copy.deepcopy(self.base)
            r_wt["scopes"]["work"]["sheep"] = {"publish": "pages", "team": "t-work", "repo_teams": {wt_key: "t-c"}}
            self.assertIsNone(common.scope_sheep(self.crew_wt, reg=r_wt, mode="document"), wt_key)
            self.assertIsNone(common.scope_sheep(self.crew, reg=r_wt, mode="document"), wt_key)
            self.assertEqual(common.scope_sheep(self.sib, reg=r_wt, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, wt_key)
        # Items 4 & 8: case-different absolute/tilde globs through symlinked PROJECTS or parent dir fence symlinked checkouts
        phys_l, phys_e = ROOT / "phys-linked", ROOT / "phys-ext"
        for d in (phys_l, phys_e):
            d.mkdir(exist_ok=True)
            _git("init", "-q", str(d))
        linked = PROJ / "linked"
        if not linked.exists() and not linked.is_symlink():
            linked.symlink_to(phys_l, target_is_directory=True)
        real_dir, sym_dir = ROOT / "real-parent", ROOT / "sym-parent"
        real_dir.mkdir(exist_ok=True)
        if not sym_dir.exists() and not sym_dir.is_symlink():
            sym_dir.symlink_to(real_dir, target_is_directory=True)
        abs_link = sym_dir / "ext-repo"
        if not abs_link.exists() and not abs_link.is_symlink():
            abs_link.symlink_to(phys_e, target_is_directory=True)
        udir = ROOT / "u-dir-sym"
        udir.mkdir(exist_ok=True)
        link_proj = udir / "projects"
        if not link_proj.exists() and not link_proj.is_symlink():
            link_proj.symlink_to(PROJ, target_is_directory=True)
        r_sym = {"repos": {"linked": {}, "sib": {}, str(abs_link): {}}, "scopes": {"work": {
            "repos": ["linked", "sib", str(abs_link)], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work"},
        }}}
        with mock.patch.dict(os.environ, {"HOME": str(udir)}):
            for pat in ("~" + "/projects/l*", "~" + "/projects/L*", f"{PROJ.resolve()}/L*", f"{link_proj}/L*"):
                r = copy.deepcopy(r_sym)
                r["scopes"]["work"]["sheep"]["repo_teams"] = {pat: "t-l"}
                self.assertIsNone(common.scope_sheep(linked, reg=r, mode="document"), pat)
                self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                                 {"publish": "pages", "team": "t-work", "repo_team": False}, pat)
        for pat in (f"{real_dir}/ext*", f"{real_dir}/Ext*", f"{real_dir.resolve()}/Ext*"):
            r = copy.deepcopy(r_sym)
            r["scopes"]["work"]["sheep"]["repo_teams"] = {pat: "t-e"}
            self.assertIsNone(common.scope_sheep(abs_link, reg=r, mode="document"), pat)
            self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, pat)
        # Symlinked absolute key: non-glob and relative-glob spellings fence abs_link (both modes), spare sib;
        # parent-directory relative globs stay unfenced
        for bad_k in (f"{sym_dir}/Ext-Repo", f"{real_dir}/Ext-Repo", "ext-repo", "Ext-Repo", "ext-repo.git",
                      "owner/ext-repo", "https://github.com/acme/ext-repo.git", "ext-*"):
            r = copy.deepcopy(r_sym)
            r["scopes"]["work"]["sheep"]["repo_teams"] = {bad_k: "t-e"}
            self.assertTrue(common.sheep_repo_problems("work", r["scopes"]["work"], r), bad_k)
            self.assertIsNone(common.scope_sheep(abs_link, reg=r, mode="document"), bad_k)
            self.assertIsNone(common.scope_sheep(abs_link, reg=r), bad_k)
            self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, bad_k)
        for pglob in ("*sym-parent*", "*real-parent*"):
            r = copy.deepcopy(r_sym)
            r["scopes"]["work"]["sheep"]["repo_teams"] = {pglob: "t-e"}
            self.assertEqual(common.scope_sheep(abs_link, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, pglob)

    def test_bracket_paths_and_keys_fall_through_literal_checks(self):
        # Bracket in PROJECTS path: literal absolute path and case-mismatched spellings fence crew, spare sib
        bproj = ROOT / "work[1]" / "projects"
        bcrew, bsib = bproj / "crew", bproj / "sib"
        for d in (bcrew, bsib):
            d.mkdir(parents=True, exist_ok=True)
            _git("init", "-q", str(d))
        r_b = {"repos": {"crew": {}, "sib": {}}, "scopes": {"work": {
            "repos": ["crew", "sib"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work"},
        }}}
        with mock.patch.object(common, "PROJECTS", bproj):
            for bad_k in (str(bproj / "crew"), str(bproj / "Crew"), str(bproj / "crew.git")):
                r = copy.deepcopy(r_b)
                r["scopes"]["work"]["sheep"]["repo_teams"] = {bad_k: "t-c"}
                self.assertTrue(common.sheep_repo_problems("work", r["scopes"]["work"], r), bad_k)
                self.assertIsNone(common.scope_sheep(bcrew, reg=r, mode="document"), bad_k)
                self.assertIsNone(common.scope_sheep(bcrew, reg=r), bad_k)
                self.assertEqual(common.scope_sheep(bsib, reg=r, mode="document"),
                                 {"publish": "pages", "team": "t-work", "repo_team": False}, bad_k)
        # Bracket in registered repo key: case-mismatched key, literal path and .git suffix fence it, spare sib
        cx = PROJ / "client-[x]"
        cx.mkdir(exist_ok=True)
        _git("init", "-q", str(cx))
        r_cx = {"repos": {"client-[x]": {}, "sib": {}}, "scopes": {"work": {
            "repos": ["*", "sib"], "confidential": True,
            "sheep": {"publish": "pages", "team": "t-work"},
        }}}
        for bad_k in ("Client-[x]", str(PROJ / "client-[x]"), "client-[x].git"):
            r = copy.deepcopy(r_cx)
            r["scopes"]["work"]["sheep"]["repo_teams"] = {bad_k: "t-c"}
            self.assertTrue(common.sheep_repo_problems("work", r["scopes"]["work"], r), bad_k)
            self.assertIsNone(common.scope_sheep(cx, reg=r, mode="document"), bad_k)
            self.assertIsNone(common.scope_sheep(cx, reg=r), bad_k)
            self.assertEqual(common.scope_sheep(self.sib, reg=r, mode="document"),
                             {"publish": "pages", "team": "t-work", "repo_team": False}, bad_k)


if __name__ == "__main__":
    unittest.main()
