"""S5: all 52 naming shapes through the shared judge, ask, CLI and gate.vet, offline.

Reuse the real Git trees and run every S4/S16 naming regression before judging them. Every
request and key read is a recording stand-in; registry, logs, HOME and config belong to the fixture.
"""
import contextlib
import copy
import functools
import io
import json
import os
from pathlib import Path
import runpy
import sys
import time
from unittest.mock import patch

MOD = str(Path(__file__).resolve().parents[1])
sys.argv = [__file__, MOD]
with contextlib.redirect_stdout(io.StringIO()):
    F = runpy.run_path(os.path.join(MOD, "tests", "jev_named.py"))
j, P, T = F["jev"], F["P"], F["T"]
gate = j.common.load_source("gate", os.path.join(MOD, "bin", "gate"))
gate._JEV = j
REG = copy.deepcopy(F["REG"])
REG["scopes"] = {"umbrella": {"repos": ["*"]},
                 "c-client": {"repos": ["client/*"], "confidential": True},
                 "c-demo": {"repos": ["org/demo"], "confidential": True},
                 "c-exact": {"repos": ["exact/priv"], "confidential": True}}
j.GUARDED = ("notes",)
Q = {"q": {"type": "noul", "instructions": "Is it so?"}}
CALLS, LOGS = [], []
jev_log = j._log
# A loaded runner may take seconds to start the worker: only the stalled case below is about the bound.
bounded = j._bounded_confidential
assert bounded.__defaults__ == (2,)
j._bounded_confidential = functools.partial(bounded, timeout=60)


def request(*args):
    CALLS.append(args)
    return {"model": "fixture", "answers": {"q": {"noul": 0.9}}, "usage": {}}, "fixture", 1


def verdict(src, reg=REG, cwd=False):
    with patch.object(j.common, "read_registry", return_value=(reg, False)) as read:
        n, why = j._judged(src, "typesafe", from_cwd=cwd)
        assert read.call_count == 1
        return n, why


def matrix(tag, src, confidential=False, guarded=False, cwd=False, reg=REG):
    """Judge with/without the file, preserving every refusal of the pre-S5 rules too."""
    for snapshot in (reg, None):
        with patch.object(j.common, "read_registry", return_value=(snapshot, False)) as read:
            n = j.named(src, reg=snapshot or {}, from_cwd=cwd)
            old = j.repo_of(src) if cwd else src
            old_held = j.confidential_holders(old, reg=snapshot or {})
            baseline = old in j.GUARDED or old_held is None or bool(old_held)
            for vendor, provider in (("typesafe", "jev"), ("openai", "codex"),
                                     ("google", "antigravity"), ("anthropic", "claude")):
                for allow in (False, True):
                    want = guarded or (snapshot is not None and confidential and vendor != "anthropic" and not allow)
                    why = j.refusal(n, vendor, allow, source=src, reg=snapshot or {}, from_cwd=cwd)
                    assert bool(why) == want, (tag, src, vendor, allow, snapshot is None, why, n)
                    if vendor == "typesafe" and not allow:
                        assert not baseline or why, ("lost main refusal", tag, src)
                    try:
                        result = gate.vet({"site": "fixture", "provider": provider}, None if cwd else src, allowlisted=allow)
                    except gate.GateError as e:
                        assert want and "quote per vendor" in str(e), (tag, e)
                    else:
                        assert not want and result is None, (tag, result)
                    assert gate.vet({"site": "fixture", "provider": provider}, None if cwd else src,
                                    approved={vendor: "owner quote"}, allowlisted=allow) == ("owner quote" if want else None)
            # ask's default cwd is exercised separately; here use the original path/claim.
            if not cwd:
                before = len(CALLS)
                try:
                    j.ask("state", Q, source=src, caller="fixture")
                except j.JevError as e:
                    assert (guarded or (snapshot is not None and confidential)) and "say-so" in str(e), (tag, e)
                else:
                    assert not guarded and not (snapshot is not None and confidential), tag
                assert len(CALLS) - before == int(not guarded and not (snapshot is not None and confidential)), tag
                j.ask("state", Q, source=src, approved="owner quote", caller="fixture")
                assert LOGS[-1]["source"] == n.label and not (n.label or "").startswith("/"), tag
            assert read.call_count > 0


def row(tag, key, conf=False, guard=False, suffix="", cwd=False):
    matrix(tag, F.get(key, key) + suffix, conf, guard, cwd)


with patch.object(j, "_request", side_effect=request), patch.object(j, "_key_and_path", return_value=("fixture", None)), patch.object(j, "_log", side_effect=LOGS.append):
    # The original 52 probe rows. 12 and 15 use their relative state paths below.
    for tag, key, conf, guard, suffix in (
        ("01", "r_open", False, False, ""), ("02", "r_open", False, False, "/sub"),
        ("03", "r_app", False, False, ""), ("04", "r_client_site", True, False, ""),
        ("05", "r_unlisted", False, False, ""), ("06", "r_open_nested", False, False, ""),
        ("07", "r_open_wt", False, False, ""), ("08", "r_open_wt_nested", False, False, ""),
        ("09", "r_secret_wt", True, False, ""), ("10", "r_open_wt_in", False, False, ""),
        ("11", "r_open_wt_out", False, False, ""), ("13", "r_demo_real", True, False, "/state.txt"),
        ("14", "r_linked_real", False, False, ""), ("16", "r_notes_real", False, True, "/x.md"),
        ("17", "f_client_plain", True, False, ""), ("18", "f_open_plain", False, False, ""),
        ("22", "link_unreg", False, False, ""), ("23", "link_conf", True, False, ""),
        ("24", "f_outside_plain", False, False, ""), ("26", "r_bare_main", False, False, ""),
        ("27", "proj_link", False, False, "/open"), ("28", "r_sub", False, False, ""),
        ("29", "r_srv_secret", True, False, ""), ("30", "r_outside", False, False, ""),
        ("31", "link_ext", False, False, "/f.json"), ("32", "r_sep", False, False, ""),
        ("33", "r_abs", False, False, "/sub"), ("34", "app", False, False, ""),
        ("35", "Org/App", False, False, ""), ("36", "nosuch", False, False, ""),
        ("37", "/qxci/projects/org/app", False, False, ""),
        ("38", "/qxci/projects/client/unlisted", True, False, ""),
        ("39", "/qxci/projects/open/" + F["WT"] + "/t", False, False, ""),
        ("40", "/qxci/projects/open/" + F["WT"] + "/t/nested", False, False, ""),
        ("41", "/qxci/elsewhere/foo", False, False, ""),
        ("42", "r_forged", False, False, ""), ("43", "r_gitlink", False, False, ""),
        ("44", "r_conf_nested", True, False, ""), ("45", "/qxci/projects/notes/sub", False, True, ""),
        ("46", "/qxci/elsewhere/notes/sub", False, True, ""), ("47", "r_notes_wt_nested", False, True, ""),
        ("48", "r_notes_out_nested", False, True, ""), ("49", "r_exact_wt_nested", True, False, ""),
        ("50", "r_exact_wt_gone", True, False, ""), ("51", "r_notes_wt_gone", False, True, ""),
    ):
        row(tag, key, conf, guard, suffix)
    for parent in (F["H"], P):
        os.mkdir(os.path.join(parent, ".git"))
        try:
            row("19", "f_client_plain", True)
            row("20", "f_open_plain")
            row("21", "r_open")
            if parent == F["H"]: matrix("52", F["wfile"](os.path.join(parent, "s5-state.json")))
        finally:
            os.rmdir(os.path.join(parent, ".git"))
    matrix("25", os.path.dirname(F["f_outside_plain"]), True, cwd=True)
    cwd0 = os.getcwd()
    try:
        for tag, folder, state, guard in (("12", F["r_demo_real"], "./state.txt", False),
                                          ("15", F["r_notes_real"], "./x.md", True)):
            os.chdir(folder)
            matrix(tag, state, not guard, guard)
    finally:
        os.chdir(cwd0)

    # S4/S16's carried source-claim controls, distinct from holder names and registered keys.
    nested = copy.deepcopy(REG)
    nested["scopes"]["nested"] = {"confidential": True, "repos": ["open/nested", "org/team/hidden"]}
    for src in (F["r_open"], F["r_open"] + "/" + F["WT"], F["r_open_wt"], P + "/client", "client", "org", "org/team"):
        assert verdict(src, nested)[1], src
    assert verdict(F["r_open"] + "/sub", nested)[1] is None
    assert verdict(F["r_open"] + "/sub", nested, cwd=True)[1]
    assert verdict(F["r_app"], nested)[1] is None
    os.makedirs(F["r_open"] + "/secret", exist_ok=True)
    assert verdict(F["r_open"] + "/secret")[1]  # source basename, not a checkout subdir name
    os.symlink(os.path.join(T, "plain"), P + "/client/out")
    assert verdict(P + "/client/out/..")[1]  # main's textual .. fold
    for src in (F["outside_client"],):
        assert verdict(src)[1] is None, src
    linked = copy.deepcopy(REG)
    linked["scopes"]["linked"] = {"confidential": True, "repos": ["client-link/hidden"]}
    assert verdict(P + "/client-link", linked)[1]
    absolute = copy.deepcopy(REG)
    absolute["scopes"]["absolute"] = {"confidential": True, "repos": [T + "/plain/hidden"]}
    assert verdict(T + "/plain", absolute)[1]
    assert verdict(T + "/plain/state.json", absolute)[1] is None
    for exists in (False, True):
        if exists: os.makedirs(P + "/" + F["WT"] + "/top-wt")
        for root in (P, F["proj_link"]):
            for suffix in (F["WT"], F["WT"] + "/top-wt"):
                assert verdict(root + "/" + suffix)[1], (exists, root, suffix)

    # Scope-only globs/literals and absolute intermediate holders are evidence even without repo keys.
    scope_only = {"repos": {}, "scopes": {"scope-only": {"confidential": True, "repos": ["client/*-conf"]}}}
    assert verdict(P + "/client/plain-conf/sub/notes.json", scope_only)[1]
    scope_only["scopes"]["scope-only"]["repos"] = [T + "/plain"]
    assert verdict(T + "/plain/state.json", scope_only)[1]
    # An absolute glob or alias entry holds everything below what it takes, folders deep, as council_scope has it.
    deep_plain, alias_plain = os.path.join(T, "s5-srv", "a-conf", "sub", "deep"), os.path.join(T, "s5-data", "plain", "sub", "deep")
    for folder in (deep_plain, alias_plain): os.makedirs(folder)
    os.symlink(os.path.join(T, "s5-data", "plain"), os.path.join(T, "s5-alias"))
    for entry, folder in ((T + "/s5-srv/*-conf", deep_plain), (T + "/s5-alias", alias_plain)):
        scope_only["scopes"]["scope-only"]["repos"] = [entry]
        for src in (os.path.dirname(folder), folder + "/x.json"):
            assert verdict(src, scope_only)[1], (entry, src)
        assert verdict(T + "/plain/state.json", scope_only)[1] is None, entry
    # A cwd is judged by its repo, not its folder's own name; a glob never takes a file's name inside an open repo.
    leafs = {"repos": {"client/site": {}, "client/t": {}, "open": {}},
             "scopes": {"leafs": {"confidential": True, "repos": ["client/site", "client/t"]}}}
    os.makedirs(F["r_open"] + "/site", exist_ok=True)
    assert verdict(F["r_open"] + "/site", leafs)[1]
    for src in (F["r_open"] + "/site", F["r_open"] + "/" + F["WT"] + "/t"):
        assert os.path.isdir(src) and verdict(src, leafs, cwd=True)[1] is None, src
    stars = {"repos": {"open": {}}, "scopes": {"stars": {"confidential": True, "repos": ["client-*"]}}}
    assert verdict(F["wfile"](F["r_open"] + "/client-list.json"), stars)[1] is None
    for folder in (T + "/plain", P + "/s5-new"):   # outside any checkout too
        os.makedirs(folder, exist_ok=True)
        assert verdict(F["wfile"](folder + "/client-list.json"), stars)[1] is None, folder
    own = F["mkrepo"](os.path.join(T, "client-clone"))   # a file named as its own repo takes no name from it
    for src in (P + "/client-x", "client-x", own, F["wfile"](own + "/client-clone")): assert verdict(src, stars)[1], src
    # A git hook's GIT_DIR names the hook's repo, never the source's.
    with patch.dict(os.environ, {"GIT_DIR": F["r_client_site"] + "/.git"}):
        for src in (F["r_open"], F["r_open"] + "/client-list.json"): assert verdict(src)[1] is None, src
    # .. out of a guarded folder leaves it; .. into one does not.
    for src, held in ((P + "/notes/../open/x.json", None), (P + "/open/../notes/x.md", "guarded"),
                      ("/qxci/projects/x/../notes/a", "guarded")):
        assert verdict(src)[1] == held, src
    for raw in (None, "?", "", "x\0y", "x\ud800y", P, F["loop_a"]):
        assert verdict(raw)[1], repr(raw)
    # Valid empty member lists are equivalent: absent, null or []. Exercise ask and every
    # vet vendor/allowlist combination, with a registered claim and its physical checkout.
    for members in ({}, {"repos": None}, {"repos": []}):
        empty_scope = {"repos": {"open": {}}, "scopes": {"empty": {"confidential": True, **members}}}
        assert not j.common.registry_malformed(empty_scope)
        for src in ("open", F["r_open"]):
            matrix("empty members %r" % members, src, reg=empty_scope)
    with patch.object(j.common, "read_registry", return_value=(None, True)):
        n, why = j._judged("open", "typesafe")
        assert why and j.refusal(n, "anthropic", reg={}, torn=True) is None
        assert j.refusal(n, "openai", True, reg={}, torn=True) is None
    with patch.object(j.common, "fenced_scopes", side_effect=PermissionError("fixture")):
        assert verdict(F["r_open"])[1]
    with patch.object(j, "GUARDED", ("org/held", "sealed", "notes")):
        for src in ("/qxci/projects/org/held/sub", "/qxci/elsewhere/sealed/sub"):
            n = j.named(src, reg={})
            assert j.refusal(n, "anthropic", True, source=src, reg={}) == "guarded"
        plain_guarded = os.path.join(T, "notes")
        os.makedirs(plain_guarded)
        n = j.named(plain_guarded, reg={}, from_cwd=True)
        assert n.unknown and j.refusal(n, "anthropic", True, source=plain_guarded, reg={}) == "guarded"

    # Forward hops and metadata holder paths from S16. The source is open, its holders are not.
    for src in (F["r_open"] + "/s16-to-sec-sub/s16-open.json", F["r_open"] + "/s16-live.json",
                F["r_open"] + "/s16-dang.json"):
        assert verdict(src)[1], src
    leaf_reg = {"repos": {}, "scopes": {"leaf": {"confidential": True, "repos": ["elsewhere/private"]}}}
    assert verdict(F["meta_group_alias"] + "/private/out.json", leaf_reg)[1]
    leaf_reg["scopes"]["leaf"]["repos"] = ["s16-meta-client/*-conf"]
    assert verdict(F["ancestor_owner"], leaf_reg)[1]
    leaf_reg["scopes"]["leaf"]["repos"] = ["elsewhere/secret", "elsewhere/s16-pointer-file-link", "elsewhere/s16-pointer-outer-link"]
    assert verdict(F["pointer_owner"], leaf_reg)[1] is None
    group_target = F["mkrepo"](os.path.join(T, "s5-group", "app"))
    group_alias = P + "/s5-group-alias"
    os.symlink(os.path.dirname(group_target), group_alias)
    leaf_reg["scopes"]["leaf"]["repos"] = ["elsewhere/s5-group-alias"]
    for suffix in ("/app", "/app/state.json", "/app/missing.json"):
        assert verdict(group_alias + suffix, leaf_reg)[1] is None
    leaf_reg["scopes"]["leaf"]["repos"] = ["elsewhere/s16-file-client"]
    assert verdict(F["plain_out_alias"] + "/out.json", leaf_reg)[1]

    # CLI judges the actual state path even with an explicit open source, including physical .. after a link.
    qfile = F["wfile"](os.path.join(T, "s5-q.json"), json.dumps(Q))
    for state, held in ((F["f_outside_plain"], False), (F["link_conf"], True),
                        (F["r_notes_real"] + "/x.md", True), (F["r_client_site"] + "/s5-state.json", True)):
        if not os.path.exists(state): F["wfile"](state)
        before = len(CALLS)
        with patch.object(j.common, "read_registry", return_value=(REG, False)), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert j.main(["ask", "--questions", qfile, "--state", state, "--source", "open"]) == int(held), state
        assert len(CALLS) - before == int(not held), state
    physical = F["r_open"] + "/s5-physical"
    os.symlink(F["r_client_secret"] + "/sub", physical)
    try:
        os.chdir(F["r_open"])
        with patch.object(j.common, "read_registry", return_value=(REG, False)), contextlib.redirect_stderr(io.StringIO()):
            assert j.main(["ask", "--questions", qfile, "--state", "s5-physical/../state.json", "--source", "open"]) == 1
    finally:
        os.chdir(cwd0)

    # Default cwd and both JSONL writers log Named.label, including a failing adapter.
    try:
        os.chdir(F["r_app"])
        with patch.object(j.common, "read_registry", return_value=(REG, False)), contextlib.redirect_stderr(io.StringIO()):
            j.ask("state", Q)
        assert LOGS[-1]["source"] == "org/app"
        os.chdir(os.path.dirname(F["f_outside_plain"]))
        with patch.object(j.common, "read_registry", return_value=(REG, False)), contextlib.redirect_stderr(io.StringIO()):
            try: j.ask("state", Q)
            except j.JevError as e: assert os.getcwd() in str(e), e   # the refusal names what was given
            else: raise AssertionError("unknown cwd reached API")
        # On a Claude row, a cwd nothing names asks for no login pick; one in a repo is the route.
        clone = F["mkrepo"](os.path.join(T, "s5-clones", "app"))
        for folder, route in ((os.path.dirname(F["f_outside_plain"]), None), (F["r_app"], "org/app"), (clone, "app")):
            os.chdir(folder)
            with patch.object(j.common, "read_registry", return_value=(REG, False)), \
                    patch.object(gate, "resolve", return_value={"site": "fixture", "kind": "classify", "provider": "claude"}), \
                    patch.object(gate, "_log"), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(gate, "_classify_claude", return_value={"items": {}, "model": "fixture", "cost_usd": 0}) as sent:
                gate.classify("fixture", {"q": "state"}, "so?", {"yes": "y", "no": "n"})
            assert sent.call_args[1]["source"] == route, folder
        # On a Jev row a cwd stays a cwd: ask() judges it by its repo too, not by the folder's own name.
        os.chdir(F["r_open"] + "/site")
        with patch.object(j.common, "read_registry", return_value=(leafs, False)), \
                patch.object(gate, "resolve", return_value={"site": "fixture", "kind": "classify", "provider": "jev"}), \
                patch.object(gate, "_log"), contextlib.redirect_stderr(io.StringIO()):
            before = len(CALLS)
            gate.classify("fixture", {"q": "state"}, "so?", {"yes": "y", "no": "n"})
            assert len(CALLS) == before + 1 and LOGS[-1]["source"] == "open"
        # A relative Path is main's bare claim as well, from any folder.
        for src in (Path("client"), "client"): assert verdict(src)[1], repr(src)
        assert verdict(Path("."))[1] is None
        # An explicit source is named as given: `open` itself is not what is held.
        with patch.object(j.common, "read_registry", return_value=(leafs, False)):
            try: j.ask("state", Q, source=os.getcwd())
            except j.JevError as e: assert os.getcwd() in str(e), e
            else: raise AssertionError("a confidential leaf passed")
    finally:
        os.chdir(cwd0)
    for provider in ("jev", "claude"):
        with patch.object(j.common, "read_registry", return_value=(REG, False)), patch.object(gate, "resolve", return_value={"site": "fixture", "kind": "classify", "provider": provider}), patch.object(gate, "_classify_jev", return_value={"items": {}, "model": "fixture", "cost_usd": 0}), patch.object(gate, "_classify_claude", return_value={"items": {}, "model": "fixture", "cost_usd": 0}), patch.object(gate, "_log", side_effect=LOGS.append):
            gate.classify("fixture", {"q": "state"}, "so?", {"yes": "y", "no": "n"}, source=F["r_app"])
            assert LOGS[-1]["source"] == "org/app"

    jpath, gpath = os.path.join(T, "s5-jev.jsonl"), os.path.join(T, "s5-gate.jsonl")
    with patch.dict(os.environ, {"JEV_LOG": jpath, "GATE_LOG": gpath}), patch.object(j.common, "read_registry", return_value=(REG, False)), patch.object(j, "_log", side_effect=jev_log):
        j.ask("state", Q, source=F["r_app"])
        with patch.object(j, "_request", side_effect=j.JevError("fixture failure")):
            try: j.ask("state", Q, source=F["r_app"])
            except j.JevError: pass
            else: raise AssertionError("request failure lost")
        with patch.object(gate, "resolve", return_value={"site": "fixture", "kind": "classify", "provider": "jev"}):
            gate.classify("fixture", {"q": "state"}, "so?", {"yes": "y", "no": "n"}, source=F["r_app"])
            with patch.object(gate, "_classify_jev", side_effect=gate.GateError("fixture failure")):
                try: gate.classify("fixture", {"q": "state"}, "so?", {"yes": "y", "no": "n"}, source=F["r_app"])
                except gate.GateError: pass
                else: raise AssertionError("adapter failure lost")
    for path, statuses in ((jpath, [200, "error", 200]), (gpath, ["ok", "error"])):
        with open(path) as stream: records = [json.loads(line) for line in stream]
        assert [r["status"] for r in records] == statuses
        assert all(r["source"] == "org/app" for r in records)

# CI: the glob takes an absent sibling too; a literal member keeps its path boundary.
adjacent = {"repos": {"lab/vault": {}, "lab/site": {}, "open": {}},
            "scopes": {"private": {"repos": ["lab/*"], "confidential": True}}}
for projects in (Path(P), Path(F["H"]) / "work"):
    with patch.object(j.common, "PROJECTS", projects):
        src = str(projects / "lab" / "vaulted")
        n, why = verdict(src, adjacent)
        assert why, ("scope glob must take the adjacent path", n)
        literal = copy.deepcopy(adjacent)
        literal["scopes"]["private"]["repos"] = ["lab/vault"]
        n, why = verdict(src, literal)
        assert why is None, ("adjacent confidential path", n, j._source_claims(src))
        assert verdict(str(projects / "lab" / "vault" / "docs"), literal)[1]

# A readable state alias into notes remains guarded when its regular .git cannot be read,
# even without a registry and for Anthropic or an allowlisted call.
bad_notes = os.path.join(T, "s5-unread", "notes")
state = F["wfile"](os.path.join(bad_notes, "state.json"), "state")
dotgit = F["wfile"](os.path.join(bad_notes, ".git"), "gitdir: /unused\n")
alias = os.path.join(T, "s5-readable-alias.json")
os.symlink(state, alias)
os.chmod(dotgit, 0)
try:
    if os.geteuid() != 0:   # root reads a mode-0 file
        with patch.object(j.common, "read_registry", return_value=(None, False)):
            n = j.named(alias, reg={})
            assert n.unknown and state in n.names and not n.keys
            for vendor, provider in (("typesafe", "jev"), ("anthropic", "claude"), ("openai", "codex")):
                assert j.refusal(n, vendor, True, source=alias, reg={}) == "guarded"
                try: gate.vet({"provider": provider}, alias, allowlisted=True)
                except gate.GateError: pass
                else: raise AssertionError("unread guarded alias passed " + vendor)
            with patch.object(j, "_request") as sent, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                assert j.main(["ask", "--questions", qfile, "--state", alias, "--source", "open"]) == 1
            sent.assert_not_called()
finally:
    os.chmod(dotgit, 0o600)

# Keep the real registry reader and decoder; recursion depth varies across Python versions.
deep = Path(F["wfile"](os.path.join(T, "s5-deep.json"), "[" * 10000 + "0" + "]" * 10000))
with patch.object(j.common, "repos_json", return_value=deep):
    for decoder in (contextlib.nullcontext(), patch.object(j.common.json, "loads", side_effect=RecursionError("fixture"))):
        with decoder:
            assert j.common.read_registry() == (None, True)
            assert gate.vet({"provider": "claude"}, "open") is None
            assert gate.vet({"provider": "codex"}, "open", allowlisted=True) is None
            for provider, src, allow in (("codex", "open", False), ("claude", "notes", True)):
                try: gate.vet({"provider": provider}, src, allowlisted=allow)
                except gate.GateError: pass
                else: raise AssertionError(("unread registry lost policy", provider, src))

# Absolute members and aliases keep their matches, but no unrelated path resolution runs in
# the caller. A real worker stopped inside that lookup must return within the outer bound.
unrelated = os.path.join(T, "s5-unrelated", "private")
abs_reg = {"repos": {}, "scopes": {"private": {"confidential": True, "repos": [unrelated]}}}
abs_reg["scopes"]["empty"] = {"confidential": True, "repos": None}
lookups, resolve = [], Path.resolve
def spy_resolve(path, *args, **kwargs):
    lookups.append(str(path))
    return resolve(path, *args, **kwargs)
with patch.object(Path, "resolve", spy_resolve):
    assert verdict("open", abs_reg)[1] is None
assert unrelated not in lookups, lookups
with patch.object(j.subprocess, "Popen", side_effect=PermissionError("fixture")):
    assert verdict("open", abs_reg)[1] == "confidential"
scope_alias = os.path.join(T, "s5-absolute-scope")
os.symlink(F["r_app"], scope_alias)
alias_reg = copy.deepcopy(abs_reg)
alias_reg["scopes"]["private"]["repos"] = [scope_alias]
assert verdict(F["r_app"], alias_reg)[1] == "confidential"
assert verdict(F["r_open"], alias_reg)[1] is None
marker, workers = Path(T) / "s5-lookup-started", []
popen = j.subprocess.Popen
def stalled_lookup(argv, **kwargs):
    argv = list(argv)
    i = argv.index("-c") + 1
    argv[i] = ("from pathlib import Path\nimport time\noriginal = Path.resolve\n"
               "def stalled(self, *a, **k):\n"
               "    if str(self) == %r:\n        Path(%r).write_text('seen')\n        time.sleep(60)\n"
               "    return original(self, *a, **k)\nPath.resolve = stalled\n" % (unrelated, str(marker))) + argv[i]
    worker = popen(argv, **kwargs)
    workers.append(worker)
    return worker
try:
    start = time.monotonic()
    with patch.object(j.subprocess, "Popen", side_effect=stalled_lookup), \
            patch.object(j, "_bounded_confidential", functools.partial(bounded, timeout=12)):
        assert verdict("open", abs_reg)[1] == "confidential"
    assert time.monotonic() - start < 45   # the lookup sleeps 60
    assert marker.read_text() == "seen", "the real worker never reached the stalled lookup"
    assert workers[0].wait(timeout=5) < 0
finally:
    for worker in workers:
        if worker.poll() is None:
            worker.kill()
            worker.wait(timeout=5)

print("ok")
