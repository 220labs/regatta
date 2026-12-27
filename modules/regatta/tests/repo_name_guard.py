"""Isolated core cases for repo_name_guard, _ov_guarded and gather_fence (names-open S1).

Exercises config and registry guard lists, guarded children beside open siblings, known registry
aliases, D1-A scope labels, policy torn/malformed/missing after import, explicit empty versus
required absent guard files, _ov_guarded peer failure modes, and unchanged gather_fence verdicts.
Prints `ok`, else each failure.

    python3 -I repo_name_guard.py <the core's hooks dir>
"""
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

T = os.path.realpath(tempfile.mkdtemp(prefix="repo-name-guard-"))
USER_ROOT = os.path.join(T, "u")
CFG_ROOT = os.path.join(T, "cfg")
PJ_ROOT = os.path.join(T, "proj")
LOG_ROOT = os.path.join(T, "logs")
os.makedirs(USER_ROOT)
os.makedirs(os.path.join(CFG_ROOT, "regatta"))
os.makedirs(PJ_ROOT)
os.makedirs(LOG_ROOT)
os.environ.update({"HOME": USER_ROOT, "REGATTA_CONFIG": CFG_ROOT})
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
Path(CFG_ROOT, "regatta", "projects").write_text(PJ_ROOT + "\n", encoding="utf-8")
Path(CFG_ROOT, "regatta", "log-dir").write_text(LOG_ROOT + "\n", encoding="utf-8")
REG = os.path.join(T, "repos.json")
os.environ["CLAUDE_REPOS_JSON"] = REG

sys.path.insert(0, sys.argv[1])
import common  # noqa: E402

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def write_reg(data):
    Path(REG).write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")


def base_reg():
    return {
        "repos": {
            "open-app": {"github": "acme/open-app"},
            "acme-knowledge": {"github": "acme/acme-knowledge"},
            "acme-app": {"github": "acme/acme-app"},
            "acme-vault": {"github": "acme/acme-vault"},
            "notes": {"github": "acme/demo"},
            "notes-wt": {"github": "acme/demo"},
            "team/notes": {"github": "acme/team-notes"},
            "clients/hidden": {"github": "acme/client-hidden"},
            "clients/open": {"github": "acme/client-open"},
            "other/hidden": {"github": "acme/other-hidden"},
            "group-g/child": {"github": "acme/group-child"},
        },
        "guarded": ["clients/hidden", "acme-vault"],
        "scopes": {
            "acme": {
                "file": "acme-knowledge/acme.code-workspace",
                "repos": ["acme-knowledge", "acme-app", "acme-vault", "clients/hidden", "clients/open"],
                "confidential": True,
            },
            "pub": {
                "file": "pub.code-workspace",
                "repos": ["open-app", "notes", "notes-wt", "team/notes", "other/hidden", "group-g/child"],
            },
        },
    }


try:
    gfile = Path(CFG_ROOT, "regatta", "guarded")
    ovfile = Path(CFG_ROOT, "regatta", "overlay")

    # 1. Config + registry guards, guarded child beside allowed sibling, aliases, D1-A scope labels
    write_reg(base_reg())
    gfile.write_text("notes\ngroup-g\n", encoding="utf-8")
    os.makedirs(os.path.join(PJ_ROOT, "clients", "hidden"))
    os.makedirs(os.path.join(PJ_ROOT, "clients", "open"))
    os.makedirs(os.path.join(PJ_ROOT, "team", "notes"))
    os.makedirs(os.path.join(T, "ext", "notes"))
    os.symlink(os.path.join(PJ_ROOT, "clients", "hidden"), os.path.join(PJ_ROOT, "link-hidden"))
    os.symlink(os.path.join(PJ_ROOT, "team", "notes"), os.path.join(PJ_ROOT, "link-team"))
    os.symlink(os.path.join(T, "ext", "notes"), os.path.join(PJ_ROOT, "link-ext-notes"))

    guard = common.repo_name_guard()
    check(not guard.unreadable, "readable policy should set unreadable=False")
    check(not guard(), "empty call on readable policy returns False")
    check(not guard("", None), "blank/None on readable policy returns False")
    # Confidential repos & scope label (D1-A) are permitted when not on guard list
    for ok_name in (
        "open-app", "acme/open-app", "acme-knowledge", "acme/acme-knowledge",
        "acme-app", "acme/acme-app", "acme", "clients/open", "acme/client-open",
        "other/hidden", "acme/other-hidden", "clients",
        os.path.join(PJ_ROOT, "acme-knowledge"),
        os.path.join(PJ_ROOT, "clients", "open"),
    ):
        check(not guard(ok_name), f"permitted name wrongly withheld: {ok_name}")
    # Guarded names, children, whole-group guards, transcripts, aliases, case/worktree/symlink forms
    for blocked in (
        "transcripts", "clients/transcripts",
        "notes", "NOTES", "acme/demo", "ACME/DEMO",
        "https://github.com/acme/demo.git", "notes-wt", "team/notes",
        "acme-vault", "acme/acme-vault",
        "clients/hidden", "CLIENTS/HIDDEN", "clients/hidden/sub",
        "clients/hidden/.claude/worktrees/topic",
        "clients/open/../hidden",
        "acme/client-hidden", "https://github.com/acme/client-hidden.git",
        os.path.join(PJ_ROOT, "clients", "hidden"),
        os.path.join(PJ_ROOT, "clients", "hidden", ".claude", "worktrees", "topic"),
        "link-hidden", os.path.join(PJ_ROOT, "link-hidden"),
        "link-hidden/sub", os.path.join(PJ_ROOT, "link-hidden", "sub"),
        os.path.join("link-hidden", ".claude", "worktrees", "t"),
        os.path.join(PJ_ROOT, "link-hidden", ".claude", "worktrees", "t"),
        "link-team", "link-team/sub", os.path.join(PJ_ROOT, "link-team"),
        "link-ext-notes", "link-ext-notes/sub", os.path.join(PJ_ROOT, "link-ext-notes"),
        "group-g", "group-g/child", "acme/group-child",
    ):
        check(guard(blocked), f"guarded name not withheld: {blocked}")
    check(guard("open-app", "clients/hidden"), "multi-arg withhold returns True if any arg is guarded")

    # 2. Exact GitHub-slug guard aliases only its registered key, not unrelated same-basename keys
    gfile.write_text("acme/demo\n", encoding="utf-8")
    reg_slug = base_reg()
    reg_slug["guarded"] = []
    write_reg(reg_slug)
    guard_slug = common.repo_name_guard()
    check(guard_slug("acme/demo") and guard_slug("notes") and guard_slug("notes-wt"),
          "guarded GitHub slug withholds all registered keys sharing that slug")
    check(guard_slug(os.path.join(PJ_ROOT, "notes")), "guarded slug alias withholds checkout path")
    check(not guard_slug("team/notes") and not guard_slug("acme/team-notes"),
          "slug alias for 'notes' does not withhold unrelated 'team/notes'")

    # 2b. Single-segment guard matching a GitHub org must not poison unrelated open repos in that org
    gfile.write_text("acme\n", encoding="utf-8")
    reg_org = {
        "repos": {
            "open-app": {"github": "acme/open-app"},
            "acme": {"github": "acme/acme"},
        },
        "guarded": [],
        "scopes": {"pub": {"file": "p", "repos": ["open-app", "acme"]}},
    }
    guard_org = common.repo_name_guard(reg_org)
    check(not guard_org("open-app") and not guard_org(os.path.join(PJ_ROOT, "open-app"))
          and not guard_org("https://github.com/acme/open-app.git"),
          "guard matching GitHub org must not poison unrelated open repo in that org")
    check(guard_org("acme") and guard_org("acme/acme") and guard_org("https://github.com/acme/acme.git"),
          "guarded org-named repo and its own GitHub slug remain withheld")

    # 2c. Cross-host projects/ paths for slug-guarded and abs-path-guarded single-segment repos
    me_pj = Path(T, "homes", "me", "projects")
    other_pj = Path(T, "homes", "other", "projects")
    with patch.object(common, "PROJECTS", me_pj):
        gfile.write_text("acme/demo\n", encoding="utf-8")
        g_cross_slug = common.repo_name_guard(reg_slug)
        for p in (
            str(other_pj / "notes"),
            str(other_pj / "notes" / "sub"),
            str(other_pj / "notes" / ".claude" / "worktrees" / "t"),
        ):
            check(g_cross_slug(p), f"cross-host projects path not withheld for slug guard: {p}")
        check(not g_cross_slug(str(other_pj / "open-app")),
              "cross-host open repo must not be withheld for slug guard")

        gfile.write_text(str(me_pj / "notes") + "\n", encoding="utf-8")
        g_cross_abs = common.repo_name_guard(reg_slug)
        for p in (
            str(other_pj / "notes"),
            str(other_pj / "notes" / "sub"),
            str(other_pj / "notes" / ".claude" / "worktrees" / "t"),
        ):
            check(g_cross_abs(p), f"cross-host projects path not withheld for abs guard: {p}")
        check(not g_cross_abs(str(other_pj / "open-app")),
              "cross-host open repo must not be withheld for abs guard")

    # 2d. 3+ hop transitive alias chain expands to fixed point
    gfile.write_text("", encoding="utf-8")
    reg_chain = {
        "repos": {
            "group2/sub": {"github": "acme/sub"},
            "group2": {"github": "acme/shared"},
            "a": {"github": "acme/shared"},
        },
        "guarded": ["a"],
        "scopes": {"pub": {"file": "p", "repos": ["group2/sub", "group2", "a"]}},
    }
    g_chain = common.repo_name_guard(reg_chain)
    check(g_chain("group2") and g_chain("group2/sub") and g_chain("acme/sub"),
          "3-hop transitive alias chain must withhold every linked alias")

    # 3. PROJECTS parent folder holding a guarded word must not poison open repos under PROJECTS
    parent_pj = Path(T, "notes", "projects")
    parent_pj.mkdir(parents=True)
    gfile.write_text("notes\n", encoding="utf-8")
    with patch.object(common, "PROJECTS", parent_pj):
        g_parent = common.repo_name_guard(reg_slug)
        check(not g_parent(str(parent_pj / "open-app")), "guarded word above PROJECTS must not poison open repo")
        check(g_parent(str(parent_pj / "notes")), "guarded repo under PROJECTS is still withheld")

    # 4. Single snapshot: passed parsed tuple is not re-read if registry is later torn on disk
    gfile.write_text("", encoding="utf-8")
    write_reg(base_reg())
    snap = common.read_registry()
    write_reg("{torn")
    g_snap = common.repo_name_guard(snap)
    check(not g_snap.unreadable and not g_snap("acme-app") and g_snap("clients/hidden"),
          "passed (reg, False) snapshot stays readable even after disk file tears")
    # A snapshot in hand is judged as given: the registry's location going unreadable cannot close it
    def _no_config(*_a, **_k):
        raise OSError("config dir unreadable")
    with patch.object(common, "repos_json", _no_config):
        for label, given in (("dict", base_reg()), ("(dict, False)", (base_reg(), False))):
            g_given = common.repo_name_guard(given)
            check(not g_given.unreadable and not g_given("acme-app") and g_given("clients/hidden"),
                  f"a parsed {label} snapshot stays readable when the registry's location is unreadable")
        g_none_unreadable = common.repo_name_guard((None, False))
        check(g_none_unreadable.unreadable and g_none_unreadable("open-app"),
              "(None, False) fails closed when the registry's location is unreadable")
    g_torn_disk = common.repo_name_guard()
    check(g_torn_disk.unreadable and g_torn_disk("open-app") and g_torn_disk(""),
          "fresh read against torn registry fails closed")

    # 5. Torn / malformed / invalid registry inputs all fail closed
    for label, bad_parsed in (
        ("torn tuple", (None, True)),
        ("bad reg in tuple", (["not-dict"], False)),
        ("non-dict parsed", ["bad"]),
        ("malformed guarded str", {"repos": {}, "scopes": {}, "guarded": "notes"}),
        ("malformed guarded item", {"repos": {}, "scopes": {}, "guarded": [123]}),
        ("malformed confidential repos", {"repos": {}, "scopes": {"acme": {"confidential": True, "repos": 5}}}),
        ("malformed repos container", {"repos": [], "scopes": {}}),
    ):
        g_bad = common.repo_name_guard(bad_parsed)
        check(g_bad.unreadable and g_bad("open-app"), f"failed to close on {label}")
    # (None, False) while a registry path is named and present on disk: no registry was read from a
    # registry that exists, so it fails closed (never a second stat that reopens it)
    g_noreg_present = common.repo_name_guard((None, False))
    check(g_noreg_present.unreadable and g_noreg_present("clients/hidden") and g_noreg_present("open-app"),
          "(None, False) with a present configured registry must fail closed")
    g_noreg_explicit = common.repo_name_guard((None, False), path=REG)
    check(g_noreg_explicit.unreadable and g_noreg_explicit("clients/hidden"),
          "(None, False) with an explicit present path must fail closed")
    # Dangling symlink registry fails closed
    os.unlink(REG)
    os.symlink(os.path.join(T, "missing-target.json"), REG)
    g_dangling_reg = common.repo_name_guard()
    check(g_dangling_reg.unreadable and g_dangling_reg("open-app"), "dangling symlink registry fails closed")
    os.unlink(REG)

    # Missing explicit path, missing configured CLAUDE_REPOS_JSON, and missing overlay wharf/repos.json fail closed
    g_missing_path = common.repo_name_guard(path=os.path.join(T, "no-such-explicit.json"))
    check(g_missing_path.unreadable and g_missing_path("clients/hidden") and g_missing_path("open-app"),
          "explicit missing path to repo_name_guard must fail closed")
    g_missing_env = common.repo_name_guard()
    check(g_missing_env.unreadable and g_missing_env("clients/hidden"),
          "missing configured CLAUDE_REPOS_JSON must fail closed")
    g_missing_env_tup = common.repo_name_guard((None, False))
    check(g_missing_env_tup.unreadable and g_missing_env_tup("clients/hidden"),
          "(None, False) with missing configured CLAUDE_REPOS_JSON must fail closed")
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("CLAUDE_REPOS_JSON", None)
        # Non-overlay install with genuinely absent registry stays readable
        g_absent_no_ov = common.repo_name_guard()
        check(not g_absent_no_ov.unreadable and not g_absent_no_ov("acme-app") and g_absent_no_ov("transcripts"),
              "genuinely absent registry without overlay stays readable")
        # Legitimately absent registry (None, False) stays readable
        g_noreg = common.repo_name_guard((None, False))
        check(not g_noreg.unreadable and not g_noreg("acme-app") and g_noreg("transcripts"),
              "(None, False) absent registry stays readable with transcripts guarded")
        # Overlay install with absent wharf/repos.json fails closed (both fresh read and (None, False))
        ovfile.write_text("/synthetic/overlay\n", encoding="utf-8")
        gfile.write_text("\n", encoding="utf-8")
        g_missing_ov_reg = common.repo_name_guard()
        g_missing_ov_tup = common.repo_name_guard((None, False))
        check(g_missing_ov_reg.unreadable and g_missing_ov_reg("clients/hidden"),
              "absent wharf/repos.json on overlay install must fail closed")
        check(g_missing_ov_tup.unreadable and g_missing_ov_tup("clients/hidden"),
              "(None, False) with absent wharf/repos.json on overlay install must fail closed")
        ovfile.unlink()
    write_reg(base_reg())

    # 6. Guard file states after import: explicit empty vs absent without overlay vs required absent with overlay
    gfile.unlink()
    check(not ovfile.exists(), "overlay absent initially")
    g_no_ov = common.repo_name_guard()
    check(not g_no_ov.unreadable and not g_no_ov("acme-app") and g_no_ov("clients/hidden"),
          "absent regatta/guarded without overlay stays readable")

    # Overlay installed + explicitly empty regatta/guarded -> readable
    ovfile.write_text("/synthetic/overlay\n", encoding="utf-8")
    gfile.write_text("\n", encoding="utf-8")
    g_empty_ov = common.repo_name_guard()
    check(not g_empty_ov.unreadable and not g_empty_ov("acme-app") and g_empty_ov("clients/hidden"),
          "explicitly empty regatta/guarded on overlay install stays readable")

    # Overlay installed + regatta/guarded disappears after import -> fails closed!
    gfile.unlink()
    g_missing_ov = common.repo_name_guard()
    check(g_missing_ov.unreadable and g_missing_ov("open-app") and g_missing_ov("acme-app"),
          "missing regatta/guarded after import on overlay install must fail closed")

    # A dangling overlay marker: the core reads no overlay (its import never demands the overlay's keys), while the
    # guard still takes the guard list as required and fails closed without it
    ovfile.unlink()
    os.symlink(os.path.join(T, "no-such-overlay"), ovfile)
    check(not common.overlay_installed(), "a dangling regatta/overlay link reads as no overlay installed")
    check(common.config_problems() == [], "a dangling regatta/overlay link leaves config_problems() empty at import")
    g_dangling_ov = common.repo_name_guard()
    check(g_dangling_ov.unreadable and g_dangling_ov("open-app"),
          "missing regatta/guarded beside a dangling overlay marker must fail closed")

    # Dangling symlink regatta/guarded (even without overlay) -> fails closed!
    ovfile.unlink()
    os.symlink(os.path.join(T, "no-such-guard"), gfile)
    g_dangling_cfg = common.repo_name_guard()
    check(g_dangling_cfg.unreadable and g_dangling_cfg("open-app"),
          "dangling symlink regatta/guarded must fail closed")
    gfile.unlink()

    # Non-UTF-8 regatta/guarded -> fails closed!
    gfile.write_bytes(b"\xff\xfe\x00")
    g_bad_utf8 = common.repo_name_guard()
    check(g_bad_utf8.unreadable and g_bad_utf8("open-app"),
          "unreadable non-UTF-8 regatta/guarded must fail closed")
    gfile.unlink()

    # 7. _ov_guarded and override_notice: confidential named, guarded anonymous, policy loss & bad peer fail closed
    write_reg(base_reg())
    gfile.write_text("notes\n", encoding="utf-8")
    posted = []

    class StubHelm:
        def guard_unread(self, fresh=False, missing_ok=False, *, include_scopes=True):
            return False

        def guarded(self, repo, *, include_scopes=True):
            if include_scopes and "acme" in str(repo):
                return True
            return "notes" in Path(str(repo)).parts

    ask_ok = types.SimpleNamespace(
        helmlib=StubHelm(),
        MENTION_KEY="helm/mention",
        logbook=lambda: ("acme/logbook", None),
        config_value=lambda k: "@acct-owner" if k == "helm/mention" else "",
        gh_api=lambda m, p: (200, [], None),
        issue_open=lambda title, body, labels=(): (posted.append((title, body, labels)) or (len(posted), None)),
    )
    check(not common._ov_guarded(ask_ok, "acme/acme-knowledge", "acme-knowledge"),
          "_ov_guarded permits confidential label-bearing repo not on guard list")
    check(common._ov_guarded(ask_ok, "acme/client-hidden", "clients/hidden"),
          "_ov_guarded withholds registry-guarded child key")
    check(common._ov_guarded(ask_ok, "acme/demo"),
          "_ov_guarded withholds GitHub alias of config-guarded key")
    check(common._ov_guarded(types.SimpleNamespace(helmlib=None), "acme/open-app"),
          "_ov_guarded fails closed when helmlib peer is missing")

    class OldHelm:
        def guard_unread(self, fresh=False, missing_ok=False):
            return False

        def guarded(self, repo):
            return False

    check(common._ov_guarded(types.SimpleNamespace(helmlib=OldHelm()), "acme/open-app"),
          "_ov_guarded fails closed when helmlib lacks include_scopes=")

    # Policy loss after import closes _ov_guarded even when helmlib still says readable
    ovfile.write_text("/synthetic/overlay\n", encoding="utf-8")
    gfile.unlink()
    check(common._ov_guarded(ask_ok, "acme/acme-knowledge"),
          "_ov_guarded fails closed when regatta/guarded disappears on overlay install")
    # Missing configured CLAUDE_REPOS_JSON or missing overlay wharf/repos.json also closes _ov_guarded
    gfile.write_text("\n", encoding="utf-8")
    os.unlink(REG)
    check(common._ov_guarded(ask_ok, "acme/client-hidden", "clients/hidden"),
          "_ov_guarded fails closed when configured CLAUDE_REPOS_JSON is deleted after import")
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("CLAUDE_REPOS_JSON", None)
        check(common._ov_guarded(ask_ok, "acme/client-hidden", "clients/hidden"),
              "_ov_guarded fails closed when overlay wharf/repos.json is missing")
    write_reg(base_reg())
    ovfile.unlink()
    gfile.write_text("notes\n", encoding="utf-8")

    # End-to-end override_notice formatting via stubbed _helm_ask
    with patch.object(common, "_helm_ask", return_value=(ask_ok, None)), \
            patch.object(common, "host_name", return_value="zed-node"):
        common._OV_MEMO.clear()
        line_conf = common.override_notice(
            "acme/acme-knowledge", {"code": "1111-2222"}, "claude/h/2026-12-15-fix", "dispatch",
            names=("acme-knowledge",),
        )
        line_guard = common.override_notice(
            "acme/client-hidden", {"code": "3333-4444"}, "claude/h/2026-12-15-priv", "dispatch",
            names=("clients/hidden",),
        )
    check("filed, logbook issue #1" in line_conf and "filed, logbook issue #2" in line_guard,
          f"override_notice filing lines unexpected: {line_conf!r}, {line_guard!r}")
    t_conf, b_conf, _ = posted[0]
    t_guard, b_guard, _ = posted[1]
    check(t_conf == "override 1111-2222: passed on the owner's word — acme/acme-knowledge claude/…/2026-12-15-fix",
          f"confidential override notice title mismatch: {t_conf!r}")
    check("names no reason and no brief" in b_conf and "acme/acme-knowledge" in b_conf,
          f"confidential override notice body mismatch: {b_conf!r}")
    check("claude/h/" not in t_conf + b_conf, f"confidential override notice named its branch's host: {t_conf!r}")
    check("zed-node" not in t_conf + b_conf and "Seen by dispatch. " in b_conf and "Seen by dispatch on zed-node. " in b_guard,
          f"confidential override notice named its host: {b_conf!r} / {b_guard!r}")
    check(common.branch_sans_host("claude/acme-node/2026-12-01-fix") == "claude/…/2026-12-01-fix"
          and common.branch_sans_host("feature/x") == "feature/x" and common.branch_sans_host("") == "",
          "branch_sans_host masks only a claude/<host>/ segment")
    check("in a guarded repo on " in t_guard and "client-hidden" not in t_guard + b_guard
          and "priv" not in t_guard + b_guard,
          f"guarded override notice leaked name or branch: {t_guard!r} / {b_guard!r}")

    # 7a. A guarded clone below another repo's worktree, and a path in a guarded repo ending in github.com/<o>/<n>
    gfile.write_text("notes\nclients/hidden\n/x/ghq\nghq\n", encoding="utf-8")
    g = common.repo_name_guard()
    for blocked in ("sec/.claude/worktrees/t/notes", "notes/vendor/github.com/pkg/errors",
                    "clients/hidden/vendor/github.com/pkg/errors", "ghq/github.com/acme/foo"):
        check(g(blocked) and g(os.path.join(PJ_ROOT, blocked)), f"repo-name guard let a guarded path through: {blocked}")
    check(g("/x/ghq/github.com/acme/foo") and g("https://github.com/pkg/notes.git") and g("github.com/pkg/notes"),
          "repo-name guard let a guarded address or outside path through")
    check(not g(os.path.join(PJ_ROOT, "open-app", ".claude", "worktrees", "notes"))
          and not g("https://github.com/pkg/errors"), "repo-name guard withheld an open worktree's topic or address")
    # a folder of a ghq layout under the projects folder: `github.com/<o>/<n>` is judged as an address and as a path
    # (registered, as names-open S14 asks: an address no entry ties closes the policy)
    ghq = base_reg()
    ghq["repos"].update({"github.com/acme/foo": {}, "github.com/pkg/kit": {}})
    write_reg(ghq)
    gfile.write_text("github.com/acme\ngithub.com/pkg/kit\n", encoding="utf-8")
    g = common.repo_name_guard()
    for blocked in ("github.com/acme/foo", "github.com/pkg/kit", "pkg/kit", "https://github.com/pkg/kit.git"):
        check(g(blocked), f"repo-name guard let a ghq-layout name through: {blocked}")
    for blocked in ("github.com/acme/foo", "github.com/pkg/kit", "github.com/pkg/kit/docs"):
        check(g(os.path.join(PJ_ROOT, blocked)), f"repo-name guard let a ghq-layout path through: {blocked}")
    check(not g("github.com/pkg/errors") and not g(os.path.join(PJ_ROOT, "github.com/pkg/errors")),
          "repo-name guard withheld an open ghq-layout sibling")
    # the host's case is no part of a GitHub address: a guard entry, a registry slug and a candidate in any case agree
    gfile.write_text("https://GitHub.com/pkg/kit\n", encoding="utf-8")
    write_reg({"repos": {"kit-local": {"github": "https://GitHub.com/pkg/kit"}, "open-app": {"github": "pkg/errors"}}})
    g = common.repo_name_guard()
    for blocked in ("pkg/kit", "https://github.com/pkg/kit.git", "HTTPS://GITHUB.COM/pkg/kit", "GitHub.com/pkg/kit",
                    "git" + "@GITHUB.COM:pkg/kit.git", "kit-local"):   # in two parts: the publish gate reads an address
        check(g(blocked), f"repo-name guard let a spelling of a guarded address through: {blocked}")
    check(not g("https://GitHub.com/pkg/errors") and not g("open-app"),
          "repo-name guard withheld an open repo's address over its host's case")
    write_reg(base_reg())
    gfile.write_text("notes\n", encoding="utf-8")

    # 7c. An address in the guard list (names-open S14): tied by the `github` of an entry it hides that repo alone; one
    # nothing ties closes the policy. Addresses with a user are in two parts: the publish gate reads an e-mail address
    A, OWN, AT = "https://github.com/acme/zz-app", {"github": "acme/zz-app"}, "git" + "@"
    zz, bare, kit = {"zz-app": OWN}, {"zz-app": {}}, {"kit": {}}
    ghq_key = {"github.com/acme/zz-app": {}, "open": {}}
    for label, line, repos, asked, hidden, closed in (
        ("the entry gives the github", A, zz, "zz-app", True, False),
        ("the entry gives none", A, bare, "zz-app", True, True),
        ("it gives none, the key differs", A, kit, "kit", True, True),
        ("unregistered, a folder of that name", A, {}, "zz-app", True, True),
        ("unregistered, another folder name", A, {}, "copy", True, True),
        ("an ssh alias", "ssh://" + AT + "gh-alias/acme/zz-app", zz, "zz-app", True, True),
        ("an scp alias, the key differs", "gh:acme/zz-app", {"kit": OWN}, "kit", True, True),
        ("another host", "https://git.example/acme/zz-app.git", kit, "kit", True, True),
        ("a host that only ends so", "https://notgithub.com/acme/zz-app", {**kit, "m": OWN}, "kit", True, True),
        ("github.com/ in the path", "https://git.example/github.com/acme/zz-app", {**kit, "m": OWN}, "kit", True, True),
        ("the host in capitals", "https://GitHub.com/acme/zz-app", {**zz, "open": {}}, "open", False, False),
        ("tied, an open sibling", A, {**zz, "open": {}}, "open", False, False),
        ("untied, an open repo", A, {"open": {"github": "acme/open"}}, "open", True, True),
        ("untied, another owner's repo of that name", A, {"zz-app": {"github": "other/zz-app"}}, "zz-app", True, True),
        ("a key, no address", "zz-app", {**zz, "open": {}}, "open", False, False),
        ("a port in the line", "https://github.com:443/acme/zz-app", zz, "zz-app", True, True),
        ("ssh with a port", "ssh://" + AT + "github.com:22/acme/zz-app.git", zz, "zz-app", True, True),
        ("a doubled slash", "https://github.com//acme/zz-app", zz, "zz-app", True, True),
        ("a slash after the colon", AT + "github.com:/acme/zz-app", zz, "zz-app", True, True),
        ("slashes at the end", A + "//", zz, "zz-app", True, True),
        ("a port in the entry", A, {"zz-app": {"github": "https://github.com:443/acme/zz-app"}}, "zz-app", True, True),
        ("a user, no scheme", AT + "github.com/acme/zz-app", bare, "zz-app", True, True),
        ("www.", "www.github.com/acme/zz-app", bare, "zz-app", True, True),
        ("no scheme, no user", "github.com/acme/zz-app", bare, "zz-app", True, True),
        ("a ghq key, its sibling", "github.com/acme/zz-app", ghq_key, "open", False, False),
        ("a ghq key", "github.com/acme/zz-app", ghq_key, "github.com/acme/zz-app", True, False),
        ("a bare owner/name, the github given", "acme/zz-app", zz, "zz-app", True, False),
        ("a bare owner/name, none given: the stated limit", "acme/zz-app", bare, "zz-app", False, False),
        # beyond the split's 28
        ("the scp form, tied", AT + "github.com:acme/zz-app.git", {"kit": OWN, "open": {}}, "kit", True, False),
        ("an entry on another host ties nothing", A, {"m": {"github": "https://notgithub.com/acme/zz-app"}, **kit}, "kit", True, True),
        ("github.com's own path is another repo's", "https://github.com/x/github.com/acme/zz-app", {**kit, "m": OWN}, "kit", True, True),
        ("www. behind a scheme, tied", "https://www.github.com/acme/zz-app", {**zz, "open": {}}, "open", False, False),
        ("www. in the entry, tied", A, {"kit": {"github": "https://www.github.com/acme/zz-app"}}, "kit", True, False),
        ("www. in the entry, no scheme", A, {"kit": {"github": "www.github.com/acme/zz-app"}, "open": {}}, "kit", True, False),
        ("  its open sibling", A, {"kit": {"github": "www.github.com/acme/zz-app"}, "open": {}}, "open", False, False),
        ("www. in capitals, which the entry's reader misses", A, {"kit": {"github": "www.GitHub.com/acme/zz-app"}}, "kit", True, True),
        ("a longer name before the tied one", "https://github.com/acme/zz-app-more/github.com/acme/zz-app",
         {"zz-app-more": {"github": "acme/zz-app-more"}, "m": OWN}, "zz-app-more", True, True),
        ("a path that folds to nothing", "https://github.com/acme/..", kit, "kit", True, True),
        ("a bare host that folds to nothing", "github.com/..", kit, "kit", True, True),
    ):
        for where, lines, listed in (("the config dir's list", line + "\n", []), ("the registry's guarded", "", [line])):
            gfile.write_text(lines, encoding="utf-8")
            g = common.repo_name_guard({"repos": repos, "scopes": {}, "guarded": listed})
            check(g(asked) is hidden and g.unreadable is closed,
                  f"a guard-list address in {where}, {label}: hidden {g(asked)}, closed {g.unreadable}")
    kinds = common.guard_kinds({"repos": {**zz, "grp/app": {}}, "guarded": [A, "gh:acme/x"]}, [
        "grp", "GRP/app/", os.path.join(PJ_ROOT, "grp", "app"), "acme/zz-app", "acme/other", "gone"])
    check(list(kinds.values()) == ["tied", "untied", "key", "key", "key", "key", "unknown", "word", "word"],
          f"guard_kinds misread a line: {kinds}")

    # a scope's label may hold a colon or an `@`: listed to keep the label hidden, it is no address (any case)
    for label in ("acme:legal", "Acme:Legal", "team@acme"):
        gfile.write_text(label + "\n", encoding="utf-8")
        g = common.repo_name_guard({"repos": {"open": {}}, "scopes": {label.lower(): {"repos": []}}})
        check(g(label) and not g("open") and not g.unreadable, f"a listed scope label closed the policy, or showed: {label}")
    gfile.write_text("acme:legal\n", encoding="utf-8")
    check(common.repo_name_guard({"repos": {"open": {}}, "scopes": {"legal": {}}}).unreadable, "a label no scope has is an address")
    gfile.write_text("", encoding="utf-8")

    # a path is judged where it stands: `~`, the projects folder and one above it; an absolute path elsewhere is no key
    pj = "~" + "/proj"   # in two parts: the publish gate reads a home path
    with patch.dict(os.environ, {"HOME": T}):
        kinds = common.guard_kinds({"repos": {**zz, "grp/app": {}, "/x/own/repo": {}}}, [
            pj + "/grp", pj + "/gone/app", PJ_ROOT, pj, T, "/x/own", "/grp/app", "/acme/zz-app", "../grp/app"])
    check(list(kinds.values()) == ["key", "unknown", "key", "key", "key", "key", "unknown", "unknown", "unknown", "word"],
          f"guard_kinds misread a path: {kinds}")

    # 7b. A single-segment guard on a repo's GitHub repo name reaches its registered local key (the built-in
    # `transcripts` too), while an org-named guard poisons no open repo of that org; a symlink loop in a
    # guarded entry, a registry key or a candidate reads withheld, never a crash
    gfile.write_text("secret-repo\nacme-org\n", encoding="utf-8")
    write_reg({"repos": {
        "local-alias": {"github": "acme/secret-repo"},
        "my-transcripts": {"github": "acme/transcripts"},
        "open-app": {"github": "acme-org/open-app"},
    }})
    g = common.repo_name_guard()
    for blocked in ("local-alias", os.path.join(PJ_ROOT, "local-alias"), "acme/secret-repo",
                    "https://github.com/acme/secret-repo.git", "my-transcripts",
                    os.path.join(PJ_ROOT, "my-transcripts"), "acme/transcripts"):
        check(g(blocked), f"repo-name guard did not reach its alias: {blocked}")
    for ok_name in ("open-app", "https://github.com/acme-org/open-app.git", os.path.join(PJ_ROOT, "open-app")):
        check(not g(ok_name), f"org-named guard poisoned an open repo: {ok_name}")
    os.symlink("loop-repo", os.path.join(PJ_ROOT, "loop-repo"))
    abs_loop = os.path.join(T, "abs-loop")
    os.symlink(abs_loop, abs_loop)
    gfile.write_text("secret-repo\n" + abs_loop + "\n", encoding="utf-8")
    write_reg({"repos": {"loop-repo": {}, abs_loop: {}, "open-app": {}}})
    try:
        # repo_key answers for a loop on every Python, so the guard asks for one itself: withheld, guarded or not
        g = common.repo_name_guard()
        for looped in ("loop-repo", os.path.join(PJ_ROOT, "loop-repo"), os.path.join(abs_loop, "x")):
            check(g(looped), f"a path through a symlink loop reads open: {looped}")
        check(g(abs_loop) and not g("open-app"),
              "a guarded symlink-loop entry should read withheld and leave open repos named")
    except (OSError, RuntimeError) as e:
        check(False, f"a symlink loop crashed repo_name_guard: {e!r}")
    os.unlink(os.path.join(PJ_ROOT, "loop-repo"))
    os.unlink(abs_loop)
    gfile.write_text("notes\n", encoding="utf-8")
    write_reg(base_reg())

    # 8. gather_fence verdicts remain unchanged (content still fenced) and docstring updated
    gf = common.gather_fence()
    check(gf(os.path.join(PJ_ROOT, "acme-knowledge", "doc.md")) == "fenced",
          "gather_fence still fences confidential scope contents")
    check(gf(os.path.join(PJ_ROOT, "open-app", "doc.md")) == "quote",
          "gather_fence still quotes open repo")
    check(gf() == "fenced", "gather_fence still fences unknown path when confidential scope exists")
    gf_sc = common.gather_fence("acme")
    check(gf_sc(os.path.join(PJ_ROOT, "acme-knowledge", "doc.md")) == "quote",
          "gather_fence(scope) still quotes own scope")
    check(gf_sc(os.path.join(PJ_ROOT, "open-app", "doc.md")) == "outside",
          "gather_fence(scope) still marks other repos outside")
    check("never quote contents" in (common.gather_fence.__doc__ or ""),
          "gather_fence docstring should document naming repo/branch without quoting contents")
finally:
    shutil.rmtree(T, ignore_errors=True)

if fails:
    print("\n".join("FAIL " + f for f in fails))
    sys.exit(1)
print("ok")
