"""Tests for `helm issues setup` (docs/queue-issues-2026-11-14.md S2); stubbed GitHub REST and GraphQL, no network."""
import contextlib
import http.server
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
LIBEXEC = Path(__file__).resolve().parents[1] / "libexec"
sys.path.insert(0, str(BIN))

IMPORT_SANDBOX = tempfile.TemporaryDirectory(prefix="issues-import-")
Path(IMPORT_SANDBOX.name, "regatta").mkdir()
Path(IMPORT_SANDBOX.name, "regatta/guarded").write_text("")
IMPORT_ENV = patch.dict(os.environ, {
    "REGATTA_CONFIG": IMPORT_SANDBOX.name,
    "HOME": IMPORT_SANDBOX.name,
    "CLAUDE_REPOS_JSON": str(Path(IMPORT_SANDBOX.name) / "registry.json"),
})
IMPORT_ENV.start()
for _k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
           "CLAUDE_HOOK_NO_GITHUB", "PLAN_NO_GH", "HELM_OWNER_TOKEN", "HELM_MACHINE_TOKEN",
           "GH_TOKEN", "GITHUB_TOKEN"):
    os.environ.pop(_k, None)

import issues  # noqa: E402


class StubGitHub:
    """In-memory GitHub REST + GraphQL state for `helm issues setup`."""

    def __init__(self):
        self.tokens = {
            "t-own": {"login": "sam", "id": "U_sam", "scopes": "repo, project", "gql_project_ok": True},
            "t-bot": {"login": "bot-acct", "id": "U_bot", "scopes": "repo, project", "gql_project_ok": True},
            "t-alx": {"login": "alex", "id": "U_alex", "scopes": "repo, project", "gql_project_ok": True},
        }
        self.users = {
            "sam": {"id": "U_sam", "login": "sam", "__typename": "User"},
            "bot-acct": {"id": "U_bot", "login": "bot-acct", "__typename": "User"},
            "alex": {"id": "U_alex", "login": "alex", "__typename": "User"},
        }
        self.repos = {
            "acme/logbook": {
                "id": "R_logbook",
                "nameWithOwner": "acme/logbook",
                "isPrivate": True,
                "hasIssuesEnabled": True,
                "owner": {"__typename": "User", "id": "U_sam", "login": "sam"},
                "labels": [],
            }
        }
        self.projects = {}
        self.next_proj_num = 1
        self.calls = []

    def _auth(self, headers):
        auth = ""
        for k, v in (headers or {}).items():
            if k.lower() == "authorization":
                auth = v
                break
        if auth.startswith("Bearer "):
            tok = auth[len("Bearer "):].strip()
            return tok, self.tokens.get(tok)
        return None, None

    def request(self, method, url, headers, body=None):
        path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
        tok, info = self._auth(headers)
        self.calls.append((method, path, tok, body))
        if not info:
            return 401, {"message": "Bad credentials"}, {}

        hdrs = {}
        if info.get("scopes") is not None:
            hdrs["x-oauth-scopes"] = info["scopes"]

        if path == "/user" and method == "GET":
            return 200, {"login": info["login"], "id": info["id"]}, hdrs

        if path.startswith("/repos/") and "/labels" in path:
            slug = path[len("/repos/"):].split("/labels", 1)[0]
            repo = self.repos.get(slug)
            if not repo:
                return 404, {"message": "Not Found"}, hdrs
            if method == "GET":
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
                page = int(query.get("page", ["1"])[0])
                size = min(100, int(query.get("per_page", ["30"])[0]))
                start = (page - 1) * size
                if start + size < len(repo["labels"]):
                    hdrs["link"] = '<https://api.github.com/repos/%s/labels?per_page=%d&page=%d>; rel="next"' % (slug, size, page + 1)
                return 200, list(repo["labels"][start:start + size]), hdrs
            if method == "POST":
                if any(lbl["name"].lower() == body.get("name", "").lower() for lbl in repo["labels"]):
                    return 422, {"message": "Label already exists"}, hdrs
                lbl = {
                    "name": body.get("name"),
                    "color": body.get("color"),
                    "description": body.get("description") or "",
                }
                repo["labels"].append(lbl)
                return 201, lbl, hdrs

        if path == "/graphql" and method == "POST":
            return self._graphql(info, body or {}, hdrs)

        return 404, {"message": "Not Found"}, hdrs

    def _graphql(self, info, payload, hdrs):
        q = payload.get("query") or ""
        v = payload.get("variables") or {}

        if "projectsV2(first: 1)" in q and "viewer" in q:
            if not info.get("gql_project_ok", True):
                return 200, {
                    "errors": [{"type": "INSUFFICIENT_SCOPES",
                                "message": "Your token has not been granted the required scopes to execute this query."}]
                }, hdrs
            return 200, {
                "data": {"viewer": {"login": info["login"], "projectsV2": {"totalCount": len(self.projects)}}}
            }, hdrs

        if "projectsV2(query:" in q and "repository(owner:" in q:
            if not info.get("gql_project_ok", True):
                return 200, {"errors": [{"type": "INSUFFICIENT_SCOPES",
                                         "message": "Your token has not been granted the required scopes"}]}, hdrs
            slug = "%s/%s" % (v.get("owner"), v.get("name"))
            if slug not in self.repos:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a Repository"}]}, hdrs
            nodes = []
            for (kind, login, num), proj in sorted(self.projects.items()):
                if not any(n.get("nameWithOwner") == slug for n in proj["repositories"]["nodes"]):
                    continue
                if str(v.get("title") or "").lower() not in proj["title"].lower():
                    continue   # GitHub's query is a search: a looser match than the title
                owner = self.users.get(login) or {"__typename": "Organization", "login": login}
                nodes.append({"number": num, "title": proj["title"], "closed": proj["closed"],
                              "owner": {"__typename": owner.get("__typename", "User"), "login": owner["login"]}})
            return 200, {"data": {"repository": {"projectsV2": {"nodes": nodes}}}}, hdrs

        if "repository(owner:" in q:
            slug = "%s/%s" % (v.get("owner"), v.get("name"))
            repo = self.repos.get(slug)
            if not repo:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a Repository"}]}, hdrs
            node = {
                "id": repo["id"],
                "nameWithOwner": repo["nameWithOwner"],
                "owner": repo["owner"],
            }
            if "isPrivate" in q and "isPrivate" in repo:
                node["isPrivate"] = repo["isPrivate"]
            if "hasIssuesEnabled" in q and "hasIssuesEnabled" in repo:
                node["hasIssuesEnabled"] = repo["hasIssuesEnabled"]
            return 200, {"data": {"repository": node}}, hdrs

        if "createProjectV2(" in q:
            if not info.get("gql_project_ok", True):
                return 200, {"errors": [{"type": "INSUFFICIENT_SCOPES", "message": "insufficient scopes"}]}, hdrs
            num = self.next_proj_num
            self.next_proj_num += 1
            pid = "PVT_%d" % num
            owner_id = v.get("ownerId")
            owner_kind = "user"
            owner_login = info["login"]
            for r in self.repos.values():
                ro = r.get("owner") or {}
                if ro.get("id") == owner_id:
                    owner_login = ro.get("login") or owner_login
                    owner_kind = "org" if str(ro.get("__typename") or "").lower().startswith("org") else "user"
                    break
            linked = []
            for r in self.repos.values():
                if r["id"] == v.get("repositoryId"):
                    linked.append({"nameWithOwner": r["nameWithOwner"]})
            url_seg = "orgs" if owner_kind == "org" else "users"
            proj = {
                "id": pid,
                "number": num,
                "title": v.get("title") or "Ships",
                "url": "https://github.com/%s/%s/projects/%d" % (url_seg, owner_login, num),
                "closed": False,
                "items": {"totalCount": 0},
                "repositories": {"nodes": linked},
                "fields": {"nodes": [
                    {"__typename": "ProjectV2Field", "id": "F_title", "name": "Title", "dataType": "TITLE"},
                    {"__typename": "ProjectV2SingleSelectField", "id": "F_status", "name": "Status",
                     "dataType": "SINGLE_SELECT", "options": [
                         {"id": "O_todo", "name": "Todo", "color": "GRAY"},
                         {"id": "O_done", "name": "Done", "color": "GREEN"},
                     ]},
                ]},
                # GitHub gives a new Project one unfiltered table view.
                "views": {"nodes": [
                    {"id": "V_1", "name": "View 1", "number": 1, "layout": "TABLE_LAYOUT", "filter": None,
                     "visibleFieldIds": []},
                ]},
                "workflows": {"nodes": [
                    {"id": "W_closed", "name": "Item closed", "number": 1, "enabled": True},
                ]},
                # Stub state only: ProjectV2 has no collaborators field; a role shows as viewerCanUpdate.
                "_roles": {},
            }
            self.projects[(owner_kind, owner_login.lower(), num)] = proj
            return 200, {"data": {"createProjectV2": {"projectV2": {
                "id": pid, "number": num, "title": proj["title"], "url": proj["url"]
            }}}}, hdrs

        if "linkProjectV2ToRepository(" in q:
            proj = self._proj_by_id(v.get("projectId"))
            repo = next((r for r in self.repos.values() if r["id"] == v.get("repositoryId")), None)
            if not proj or not repo:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "not found"}]}, hdrs
            nodes = proj["repositories"]["nodes"]
            if not any(n.get("nameWithOwner") == repo["nameWithOwner"] for n in nodes):
                nodes.append({"nameWithOwner": repo["nameWithOwner"]})
            return 200, {"data": {"linkProjectV2ToRepository": {"repository": {
                "id": repo["id"], "nameWithOwner": repo["nameWithOwner"]
            }}}}, hdrs

        if "createProjectV2Field(" in q:
            inp = v.get("input") or {}
            proj = self._proj_by_id(inp.get("projectId"))
            if not proj:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "no project"}]}, hdrs
            fid = "F_%s" % inp["name"].lower()
            if inp.get("dataType") == "SINGLE_SELECT":
                opts = [{"id": "O_%s" % o["name"], "name": o["name"], "color": o.get("color", "GRAY")}
                        for o in (inp.get("singleSelectOptions") or [])]
                fnode = {"__typename": "ProjectV2SingleSelectField", "id": fid, "name": inp["name"],
                         "dataType": "SINGLE_SELECT", "options": opts}
            else:
                fnode = {"__typename": "ProjectV2Field", "id": fid, "name": inp["name"],
                         "dataType": inp.get("dataType") or "TEXT"}
            proj["fields"]["nodes"].append(fnode)
            return 200, {"data": {"createProjectV2Field": {"projectV2Field": fnode}}}, hdrs

        if "updateProjectV2Field(" in q:
            inp = v.get("input") or {}
            fid = inp.get("fieldId")
            for proj in self.projects.values():
                for fnode in proj["fields"]["nodes"]:
                    if fnode.get("id") == fid:
                        if "singleSelectOptions" in inp:
                            fnode["options"] = [{"id": "O_%s" % o["name"], "name": o["name"], "color": o.get("color", "GRAY")}
                                                for o in inp["singleSelectOptions"]]
                        if inp.get("name"):
                            fnode["name"] = inp["name"]
                        return 200, {"data": {"updateProjectV2Field": {"projectV2Field": fnode}}}, hdrs
            return 200, {"errors": [{"type": "NOT_FOUND", "message": "field not found"}]}, hdrs

        if "createProjectV2View(" in q:
            inp = v.get("input") or {}
            unknown = set(inp) - {"projectId", "name", "layout", "configuration"}
            if unknown:
                return 200, {"errors": [{"type": "INVALID", "message": "InputObject 'CreateProjectV2ViewInput' doesn't accept fields: %s" % sorted(unknown)}]}, hdrs
            cfg = inp.get("configuration") or {}
            if not isinstance(cfg, dict) or (set(cfg) - {"visibleFieldIds"}):
                return 200, {"errors": [{"type": "INVALID", "message": "Invalid ProjectV2ViewConfigurationInput"}]}, hdrs
            proj = self._proj_by_id(inp.get("projectId"))
            if not proj:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "no project"}]}, hdrs
            vnum = len(proj["views"]["nodes"]) + 1
            vnode = {
                "id": "V_%d" % vnum,
                "name": inp.get("name"),
                "number": vnum,
                "layout": inp.get("layout"),
                "filter": None,
                "visibleFieldIds": list(cfg.get("visibleFieldIds") or []),
            }
            proj["views"]["nodes"].append(vnode)
            return 200, {"data": {"createProjectV2View": {"projectV2View": vnode}}}, hdrs

        if "updateProjectV2View(" in q:
            inp = v.get("input") or {}
            if set(inp) - {"viewId", "filter", "name", "layout", "configuration"}:
                return 200, {"errors": [{"message": "Invalid UpdateProjectV2ViewInput"}]}, hdrs
            for proj in self.projects.values():
                for vnode in proj["views"]["nodes"]:
                    if vnode["id"] == inp.get("viewId"):
                        for k in ("filter", "name", "layout"):
                            if k in inp:
                                vnode[k] = inp[k]
                        if "configuration" in inp:
                            vnode["visibleFieldIds"] = list((inp["configuration"] or {}).get("visibleFieldIds") or [])
                        return 200, {"data": {"updateProjectV2View": {"projectV2View": vnode}}}, hdrs
            return 200, {"errors": [{"type": "NOT_FOUND", "message": "view not found"}]}, hdrs

        if "updateProjectV2Collaborators(" in q:
            proj = self._proj_by_id(v.get("projectId"))
            uid = v.get("userId")
            u = next((u for u in self.users.values() if u["id"] == uid), None)
            if not proj or not u:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "not found"}]}, hdrs
            proj["_roles"][u["login"].lower()] = "WRITER"
            return 200, {"data": {"updateProjectV2Collaborators": {"clientMutationId": None}}}, hdrs

        if "projectV2(number:" in q:
            if not info.get("gql_project_ok", True):
                return 200, {"errors": [{"type": "INSUFFICIENT_SCOPES", "message": "insufficient scopes"}]}, hdrs
            root = "organization" if "organization(login:" in q else "user"
            kind = "org" if root == "organization" else "user"
            key = (kind, str(v.get("login") or "").lower(), int(v.get("number") or 0))
            proj = self.projects.get(key)
            me = info["login"].lower()
            if proj and proj.get("_private") and me != key[1] and not proj.get("_roles", {}).get(me):
                # GitHub hides a private Project from a token with no role there.
                if "viewerCanUpdate" in q:
                    return 200, {"data": {"viewer": {"login": info["login"]}, root: {"projectV2": None}},
                                 "errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a ProjectV2"}]}, hdrs
                proj = None
            if "collaborators" in q:
                return 200, {"errors": [{"message": "Field 'collaborators' doesn't exist on type 'ProjectV2'",
                                         "path": ["query", root, "projectV2", "collaborators"]}]}, hdrs
            if not proj:
                return 200, {"data": {root: {"projectV2": None}}}, hdrs
            # PROJECT_QUERY reads no workflow filter. Keep fixtures to the actual selected fields.
            for wf in proj["workflows"]["nodes"]:
                assert not (set(wf) - {"id", "name", "number", "enabled"}), wf
            if "viewerCanUpdate" in q:
                can = me == key[1] or proj.get("_roles", {}).get(me) in ("WRITER", "ADMIN")
                return 200, {"data": {"viewer": {"login": info["login"]},
                                      root: {"projectV2": {"id": proj["id"], "viewerCanUpdate": can}}}}, hdrs
            out = {k: val for k, val in proj.items() if not k.startswith("_")}
            # A union member the query names no fragment for comes back with its __typename alone.
            out["fields"] = {"nodes": [n if n.get("__typename") in re.findall(r"\.\.\. on (\w+)", q)
                                       else {"__typename": n.get("__typename")} for n in proj["fields"]["nodes"]]}
            # GitHub's items() counts only items that are not archived unless archivedStates asks for
            # ARCHIVED too; `_archived` is stub state for the archived ones.
            if proj.get("_archived") and re.search(r"archivedStates:\s*\[[^\]]*\bARCHIVED\b", q):
                out["items"] = {"totalCount": int(proj["items"]["totalCount"]) + int(proj["_archived"])}
            return 200, {"data": {root: {"projectV2": out}}}, hdrs

        if "user(login:" in q:
            u = self.users.get(str(v.get("login") or "").lower())
            if not u:
                return 200, {"errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a User"}]}, hdrs
            return 200, {"data": {"user": {"id": u["id"], "login": u["login"]}}}, hdrs

        return 200, {"errors": [{"message": "unhandled query"}]}, hdrs

    def _proj_by_id(self, pid):
        return next((p for p in self.projects.values() if p.get("id") == pid), None)


class FakeCommon:
    def __init__(self, root, registry=None, torn=False):
        self.CONFIG = root / "config"
        self.PROJECTS = root / "projects"
        self.LOG_DIR = root / "logs"
        self.UNATTENDED_NAMES = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED")
        self._reg = {"machine_account": "bot-acct", "repos": {}, "scopes": {}} if registry is None else registry
        self._torn = torn

    def read_registry(self):
        return self._reg, self._torn

    def config_read(self, key):
        p = self.CONFIG / key
        if not p.exists():
            return None, None
        try:
            # the core's config_read keeps a '#' line: so does this fake
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
            return lines, None
        except OSError as e:
            return None, str(e)

    def host_name(self):
        return "laptop"

    def role_host(self, role):
        return getattr(self, "role", (None, None, ""))   # no line names a role, as the core answers then


class IssuesSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="helm-issues-test-")
        self.root = Path(self.tmp.name)
        self.common = FakeCommon(self.root)
        (self.common.CONFIG / "helm").mkdir(parents=True, exist_ok=True)
        self.stub = StubGitHub()

    def tearDown(self):
        self.tmp.cleanup()

    def _write_key(self, key, text):
        p = self.common.CONFIG / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8")

    def _run_eval(self, create=False, otk="t-own", mtk="t-bot", extra_env=None):
        env = {
            "REGATTA_CONFIG": str(self.common.CONFIG),
            "HOME": str(self.root),
            "HELM_OWNER_TOKEN": otk or "",
            "HELM_MACHINE_TOKEN": mtk or "",
        }
        if extra_env:
            env.update(extra_env)
        with patch.dict(os.environ, env, clear=False), \
                patch.object(issues, "_common", return_value=self.common), \
                patch.object(issues, "request", side_effect=self.stub.request):
            if not otk:
                os.environ.pop("HELM_OWNER_TOKEN", None)
            if not mtk:
                os.environ.pop("HELM_MACHINE_TOKEN", None)
            return issues.evaluate(create=create)

    def test_check_before_create_reports_owed(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self.stub.tokens["t-bot"]["scopes"] = "repo"
        res = self._run_eval(create=False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "owed")
        self.assertEqual(res["checks"]["keys"]["status"], "owed")
        self.assertIn("helm/ships-project", res["checks"]["keys"]["detail"])
        self.assertIn("helm/issues-host", res["checks"]["keys"]["detail"])
        self.assertEqual(res["checks"]["labels"]["status"], "owed")
        self.assertEqual(len(res["checks"]["labels"]["missing"]), 11)
        self.assertEqual(res["checks"]["project"]["status"], "owed")
        self.assertEqual(res["checks"]["fields"]["status"], "owed")
        self.assertEqual(res["checks"]["views"]["status"], "owed")
        self.assertEqual(res["checks"]["collaborator"]["status"], "owed")
        self.assertEqual(res["checks"]["token"]["status"], "owed")

    def test_create_sets_up_home_and_subsequent_check_is_ok(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        # Even while the machine token still owes `project` scope, --create succeeds using the owner's token.
        self.stub.tokens["t-bot"]["scopes"] = "repo"
        res = self._run_eval(create=True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["status"], "made")
        self.assertEqual(res["checks"]["keys"]["status"], "made")
        self.assertEqual(res["checks"]["labels"]["status"], "made")
        self.assertEqual(len(res["checks"]["labels"]["made"]), 11)
        self.assertEqual(res["checks"]["project"]["status"], "made")
        self.assertEqual(res["checks"]["project"]["spec"], "user/sam/1")
        self.assertEqual(res["checks"]["fields"]["status"], "made")
        self.assertEqual(res["checks"]["views"]["status"], "made")
        self.assertEqual(res["checks"]["auto-add"]["status"], "ok")
        self.assertEqual(res["checks"]["collaborator"]["status"], "made")
        self.assertEqual(res["checks"]["token"]["status"], "owed")

        # Verify the views received Status and Host in visibleFieldIds.
        # GitHub's default "View 1" became Steps; Ships was created beside it.
        proj = self.stub.projects[("user", "sam", 1)]
        by_name = {v["name"]: v for v in proj["views"]["nodes"]}
        self.assertEqual(sorted(by_name), ["Ships", "Steps"])
        self.assertEqual(by_name["Steps"]["id"], "V_1")
        self.assertEqual((by_name["Ships"]["layout"], by_name["Steps"]["layout"]), ("BOARD_LAYOUT", "TABLE_LAYOUT"))
        self.assertEqual((by_name["Ships"]["filter"], by_name["Steps"]["filter"]), ("label:ship", "label:step"))
        self.assertIn("from 'View 1'", res["checks"]["views"]["detail"])
        for v in proj["views"]["nodes"]:
            self.assertIn("F_status", v["visibleFieldIds"])
            self.assertIn("F_host", v["visibleFieldIds"])

        # A second --create is idempotent (all ok except token still owed).
        res2 = self._run_eval(create=True)
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["status"], "ok")
        for k in ("keys", "labels", "project", "fields", "views", "auto-add", "collaborator"):
            self.assertEqual(res2["checks"][k]["status"], "ok", k)

        # --check while machine token still lacks `project` scope reports owed (ok=False).
        chk1 = self._run_eval(create=False)
        self.assertFalse(chk1["ok"])
        self.assertEqual(chk1["status"], "owed")
        self.assertEqual(chk1["checks"]["token"]["status"], "owed")

        # Once the machine token gains `project` scope, --check is 100% green (8 ok).
        self.stub.tokens["t-bot"]["scopes"] = "repo, project"
        chk2 = self._run_eval(create=False)
        self.assertTrue(chk2["ok"], chk2)
        self.assertEqual(chk2["status"], "ok")
        self.assertEqual(chk2["counts"], {"ok": 8, "made": 0, "owed": 0, "FAIL": 0})

    def test_the_role_desk_names_the_writers_host_and_the_key_is_neither_owed_nor_seeded(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("lighthouse/hosts", "laptop")   # the line's home may be a node this list leaves out
        self.common.role = ("standby", "yard-1", "skipped: role desk runs on yard-1")
        res = self._run_eval(create=False)
        self.assertNotIn("issues-host", res["checks"]["keys"]["detail"])   # not owed
        res = self._run_eval(create=True)
        self.assertTrue(res["ok"], res)
        self.assertFalse((self.common.CONFIG / "helm/issues-host").exists())
        self._write_key("helm/issues-host", "laptop")   # an old key: the line beats it
        self.assertIn("role desk names yard-1", self._run_eval(create=False)["checks"]["keys"]["detail"])

    def test_a_closed_role_desk_fails_setup_and_writes_nothing(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self.common.role = ("closed", None, "refused: role desk is closed on laptop")
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["keys"]["status"], "FAIL")
        self.assertIn("role desk is closed", res["checks"]["keys"]["detail"])
        self.assertFalse((self.common.CONFIG / "helm/issues-host").exists())
        self.assertFalse(self.stub.projects)

    def test_private_destination_required_before_seeding_keys_or_creating_home(self):
        self._write_key("helm/logbook-repo", "acme/logbook")
        repo = self.stub.repos["acme/logbook"]
        for privacy in (False, None, "true"):
            with self.subTest(privacy=privacy):
                repo["isPrivate"] = privacy
                self.stub.calls.clear()
                result = self._run_eval(create=True)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["checks"]["project"]["status"], "FAIL")
                self.assertIn("private", result["checks"]["project"]["detail"])
                for key in issues.KEYS:
                    self.assertFalse((self.common.CONFIG / key).exists(), key)
                self.assertEqual(repo["labels"], [])
                self.assertEqual(self.stub.projects, {})
                self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                                     for method, path, _tok, body in self.stub.calls))

    def test_issues_must_be_enabled_before_setup_writes(self):
        self._write_key("helm/logbook-repo", "acme/logbook")
        repo = self.stub.repos["acme/logbook"]
        repo["hasIssuesEnabled"] = False
        before = {str(p.relative_to(self.common.CONFIG)): p.read_bytes()
                  for p in self.common.CONFIG.rglob("*") if p.is_file()}
        self.stub.calls.clear()
        result = self._run_eval(create=True)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["status"], "owed")
        self.assertIn("enable Issues", result["checks"]["project"]["detail"])
        self.assertEqual(before, {str(p.relative_to(self.common.CONFIG)): p.read_bytes()
                                  for p in self.common.CONFIG.rglob("*") if p.is_file()})
        self.assertEqual(repo["labels"], [])
        self.assertEqual(self.stub.projects, {})
        self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                             for method, path, _tok, body in self.stub.calls))

        repo["hasIssuesEnabled"] = True
        self.assertTrue(self._run_eval(create=True)["ok"])
        for enabled in (False, None):
            repo["hasIssuesEnabled"] = enabled
            for create in (False, True):
                with self.subTest(enabled=enabled, create=create):
                    self.stub.calls.clear()
                    result = self._run_eval(create=create)
                    self.assertFalse(result["ok"], result)
                    self.assertEqual(result["status"], "owed")
                    self.assertIn("Issues", result["checks"]["project"]["detail"])
                    self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                                         for method, path, _tok, body in self.stub.calls))

    def test_canonical_project_spec_still_requires_private_readable_repository(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        repo = self.stub.repos["acme/logbook"]
        proj_before = json.dumps(self.stub.projects[("user", "sam", 1)], sort_keys=True)
        for privacy in (False, None, "missing", "unreadable"):
            repo["isPrivate"] = privacy
            if privacy == "missing":
                repo.pop("isPrivate")
            if privacy == "unreadable":
                self.stub.repos.pop("acme/logbook")
            for create in (False, True):
                with self.subTest(privacy=privacy, create=create):
                    self.stub.calls.clear()
                    result = self._run_eval(create=create)
                    self.assertFalse(result["ok"], result)
                    self.assertEqual(result["status"], "FAIL")
                    self.assertEqual(result["checks"]["project"]["status"], "FAIL")
                    self.assertTrue(any(path == "/graphql" and "repository(owner:" in body["query"]
                                        for _method, path, _tok, body in self.stub.calls))
                    self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                                         for method, path, _tok, body in self.stub.calls))
                    self.assertEqual(json.dumps(self.stub.projects[("user", "sam", 1)], sort_keys=True), proj_before)
            self.stub.repos["acme/logbook"] = repo

        repo["isPrivate"] = True
        original_graphql = self.stub._graphql
        for unread in (None, ["invalid"], {"data": None}, {"errors": [{"message": "Unavailable"}]}):
            def unread_repo(info, payload, hdrs):
                if "repository(owner:" in payload.get("query", ""):
                    return 200, unread, hdrs
                return original_graphql(info, payload, hdrs)

            for create in (False, True):
                with self.subTest(unread=unread, create=create), patch.object(self.stub, "_graphql", side_effect=unread_repo):
                    self.stub.calls.clear()
                    result = self._run_eval(create=create)
                    self.assertFalse(result["ok"], result)
                    self.assertEqual(result["checks"]["project"]["status"], "FAIL")
                    self.assertFalse(any(path == "/graphql" and "mutation" in body["query"]
                                         for _method, path, _tok, body in self.stub.calls))

    def test_labels_on_later_pages_are_present_in_both_modes(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        repo = self.stub.repos["acme/logbook"]
        required = list(repo["labels"])
        unrelated = [{"name": "extra-%d" % i} for i in range(200)]
        repo["labels"] = unrelated + required
        for create in (False, True):
            with self.subTest(create=create):
                self.stub.calls.clear()
                result = self._run_eval(create=create)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["checks"]["labels"]["status"], "ok")
                reads = [path for method, path, _tok, _body in self.stub.calls
                         if method == "GET" and "/labels?" in path]
                self.assertEqual(len(reads), 3)
                self.assertIn("page=3", reads[-1])
                self.assertFalse(any(method == "POST" and "/labels" in path
                                     for method, path, _tok, _body in self.stub.calls))
                self.assertEqual(repo["labels"], unrelated + required)

        # A genuinely missing label is created only after all existing labels have been read.
        repo["labels"] = unrelated + required[:-1]
        self.stub.calls.clear()
        result = self._run_eval(create=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["checks"]["labels"]["made"], [required[-1]["name"]])
        label_calls = [(method, path) for method, path, _tok, _body in self.stub.calls if "/labels" in path]
        self.assertEqual([method for method, _path in label_calls], ["GET", "GET", "GET", "POST"])

    def test_failed_later_label_page_never_causes_duplicate_creation(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        repo = self.stub.repos["acme/logbook"]
        repo["labels"] = [{"name": "extra-%d" % i} for i in range(100)] + repo["labels"]
        original_request = self.stub.request

        def unread_page(method, url, headers, body=None):
            if "/labels?" in url and "page=2" in url:
                return 503, {"message": "Unavailable"}, {}
            return original_request(method, url, headers, body)

        for create in (False, True):
            with self.subTest(create=create), patch.object(self.stub, "request", side_effect=unread_page):
                self.stub.calls.clear()
                result = self._run_eval(create=create)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["checks"]["labels"]["status"], "FAIL")
                self.assertIn("page 2", result["checks"]["labels"]["detail"])
                self.assertFalse(any(method == "POST" and "/labels" in path
                                     for method, path, _tok, _body in self.stub.calls))

    def test_view_filters_are_checked_and_configured_through_update(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        # Ships first, Steps second (Steps is the default view this run repurposed, V_1).
        views = sorted(self.stub.projects[("user", "sam", 1)]["views"]["nodes"], key=lambda v: v["name"] != "Ships")
        for filters in ((None, None), ("", ""), ("  ", "  "), ("label:step", "label:ship"),
                        ("label:ship,step", "label:ship,step"),
                        ("is:pr label:ship", "is:pr label:step"),
                        ("-is:issue label:ship", "-is:issue label:step"),
                        ("is:issue is:pr label:ship", "is:issue is:pr label:step"),
                        ("label:ship no:label", "label:step NO:LABEL")):
            with self.subTest(filters=filters):
                for view, value in zip(views, filters):
                    view["filter"] = value
                self.stub.calls.clear()
                result = self._run_eval(create=False)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["checks"]["views"]["status"], "owed")
                self.assertIn("label:ship", result["checks"]["views"]["detail"])
                self.assertIn("label:step", result["checks"]["views"]["detail"])
                self.assertFalse(any(path == "/graphql" and "mutation" in body["query"]
                                     for _method, path, _tok, body in self.stub.calls))

                repaired = self._run_eval(create=True)
                self.assertTrue(repaired["ok"], repaired)
                self.assertEqual(repaired["checks"]["views"]["status"], "made")
                self.assertEqual([view["filter"] for view in views], ["label:ship", "label:step"])
                self.assertEqual(len(views), 2)
                updates = [body["variables"]["input"] for _method, path, _tok, body in self.stub.calls
                           if path == "/graphql" and "updateProjectV2View(" in body["query"]]
                self.assertEqual(updates, [{"viewId": "V_2", "filter": "label:ship"},
                                           {"viewId": "V_1", "filter": "label:step"}])

        views[0]["filter"] = 'is:issue label:"ship"'
        views[1]["filter"] = "label:step is:open"
        self.assertTrue(self._run_eval(create=False)["ok"])
        views[0]["filter"] = "is:pr,issue label:ship"
        views[1]["filter"] = "is:issue,pr label:step"
        self.assertTrue(self._run_eval(create=False)["ok"])
        views[0]["filter"] = 'label:ship title:"mentions no:label"'
        self.assertTrue(self._run_eval(create=False)["ok"])

    def test_extra_views_use_job_issue_eligibility_and_label_clauses(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        views = self.stub.projects[("user", "sam", 1)]["views"]["nodes"]
        extra = {"id": "V_extra", "name": "Extra", "number": 3, "layout": "TABLE_LAYOUT"}
        views.append(extra)
        for filt, expected in (
            (None, "FAIL"),
            ("", "FAIL"),
            ("  ", "FAIL"),
            ("label:running", "FAIL"),
            ("label:ship,running", "FAIL"),
            ("-label:step", "FAIL"),
            ("label:job label:running", "FAIL"),
            ("is:pr label:job", "ok"),
            ("-is:issue label:running", "ok"),
            ("label:ship label:running", "ok"),
            ("label:queued label:running", "ok"),
            ("label:running -label:job", "ok"),
            ("is:issue no:label", "ok"),
            ('label:job title:"contains no:label text"', "FAIL"),
            ('label:job title:"contains label:ship text"', "FAIL"),
            ('label:job title:"contains is:pr text"', "FAIL"),
            ("label:job title:'contains label:ship text'", "FAIL"),
            ("label:job title:'contains is:pr text'", "FAIL"),
            ('label:job -label:"needs is:pr check"', "FAIL"),
        ):
            extra["filter"] = filt
            for create in (False, True):
                with self.subTest(filter=filt, create=create):
                    self.stub.calls.clear()
                    result = self._run_eval(create=create)
                    self.assertEqual(result["checks"]["views"]["status"], expected, result)
                    self.assertEqual(result["ok"], expected == "ok", result)
                    self.assertFalse(any(path == "/graphql" and "mutation" in body["query"]
                                         for _method, path, _tok, body in self.stub.calls))

    def test_failed_view_filter_update_cannot_report_success(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        views = self.stub.projects[("user", "sam", 1)]["views"]["nodes"]
        views[0]["filter"] = None
        original_graphql = self.stub._graphql

        def refused_update(info, payload, hdrs):
            if "updateProjectV2View(" in payload.get("query", ""):
                return 200, {"errors": [{"type": "FORBIDDEN", "message": "Cannot update view"}]}, hdrs
            return original_graphql(info, payload, hdrs)

        with patch.object(self.stub, "_graphql", side_effect=refused_update):
            result = self._run_eval(create=True)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["checks"]["views"]["status"], "FAIL")
        self.assertIsNone(views[0]["filter"])

    def test_auto_add_filter_taking_job_fails_check(self):
        # Unit checks on auto_add_takes_job
        self.assertFalse(issues.auto_add_takes_job("is:issue label:ship"))
        self.assertFalse(issues.auto_add_takes_job("is:issue label:ship,step,jobs-day"))
        self.assertFalse(issues.auto_add_takes_job("is:issue label:contact,stall,deadman,budget,bug,ship,step,jobs-day"))
        self.assertFalse(issues.auto_add_takes_job("is:issue -label:job"))
        self.assertTrue(issues.auto_add_takes_job("is:issue -label:planned,queued,claimed,running,landing,stopped,lost"))
        self.assertTrue(issues.auto_add_takes_job("label:job"))
        self.assertTrue(issues.auto_add_takes_job("is:issue label:ship,step,job"))
        self.assertTrue(issues.auto_add_takes_job('label:"job"'))
        self.assertTrue(issues.auto_add_takes_job("is:issue is:open"))
        self.assertTrue(issues.auto_add_takes_job(""))

        # Full --check fails when a Project workflow filter would take a `job` issue.
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        proj = self.stub.projects[("user", "sam", 1)]

        # Safe auto-add workflow filter passes.
        proj["workflows"]["nodes"].append({
            "id": "W_auto",
            "name": "Auto-add to project",
            "number": 2,
            "enabled": True,
        })
        self._write_key("helm/auto-add", "Auto-add to project: is:issue label:ship,step,jobs-day")
        ok_res = self._run_eval(create=False)
        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["checks"]["auto-add"]["status"], "ok")

        # Filter naming `job` fails `--check`.
        self._write_key("helm/auto-add", "Auto-add to project: is:issue label:ship,job")
        bad_res = self._run_eval(create=False)
        self.assertFalse(bad_res["ok"])
        self.assertEqual(bad_res["status"], "FAIL")
        self.assertEqual(bad_res["checks"]["auto-add"]["status"], "FAIL")
        self.assertIn("job", bad_res["checks"]["auto-add"]["detail"])

        # Unfiltered auto-add workflow (`is:issue is:open`) also fails `--check`.
        self._write_key("helm/auto-add", "Auto-add to project: is:issue is:open")
        bad_unfiltered = self._run_eval(create=False)
        self.assertFalse(bad_unfiltered["ok"])
        self.assertEqual(bad_unfiltered["checks"]["auto-add"]["status"], "FAIL")

        # Disabled workflow does not fail `--check`.
        proj["workflows"]["nodes"][-1]["enabled"] = False
        (self.common.CONFIG / "helm/auto-add").unlink()
        disabled_res = self._run_eval(create=False)
        self.assertTrue(disabled_res["ok"])

        # A view targeting `job` fails `views` (D1-A: `job` is a label with no view).
        proj["views"]["nodes"].append({
            "id": "V_job",
            "name": "Jobs",
            "number": 3,
            "layout": "TABLE_LAYOUT",
            "filter": "label:job is:open",
        })
        bad_view = self._run_eval(create=False)
        self.assertFalse(bad_view["ok"])
        self.assertEqual(bad_view["checks"]["views"]["status"], "FAIL")

    def test_enabled_sub_issue_auto_add_always_fails(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        proj = self.stub.projects[("user", "sam", 1)]
        name = "Auto-add sub-issues to project"
        workflow = {"id": "W_sub", "name": name, "number": 2, "enabled": True}
        proj["workflows"]["nodes"].append(workflow)
        self.stub.calls.clear()
        # Neither a bare safe filter nor a named record can excuse the workflow that takes job sub-issues.
        for record in (None, "label:ship", "Auto-add to project: label:ship", name + ": -label:job"):
            if record is not None:
                self._write_key("helm/auto-add", record)
            for create in (False, True):
                with self.subTest(record=record, create=create):
                    res = self._run_eval(create=create)
                    self.assertFalse(res["ok"], res)
                    self.assertEqual(res["status"], "FAIL")
                    self.assertEqual(res["checks"]["auto-add"]["status"], "FAIL")
                    self.assertIn(name, res["checks"]["auto-add"]["detail"])
        self.assertTrue(workflow["enabled"])
        self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                             for method, path, _tok, body in self.stub.calls))

        # Once disabled, sub-issue auto-add needs no record and the unrelated built-in workflow still passes.
        workflow["enabled"] = False
        (self.common.CONFIG / "helm/auto-add").unlink()
        res = self._run_eval(create=False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["checks"]["auto-add"]["status"], "ok")

    def test_machine_token_scope_variants(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)

        # Classic token with read:project only -> owed
        self.stub.tokens["t-bot"]["scopes"] = "repo, read:project"
        r1 = self._run_eval(create=False)
        self.assertEqual(r1["checks"]["token"]["status"], "owed")
        self.assertIn("read:project only", r1["checks"]["token"]["detail"])

        # Fine-grained token (no X-OAuth-Scopes header) refused on GraphQL projectsV2 -> owed
        self.stub.tokens["t-bot"]["scopes"] = None
        self.stub.tokens["t-bot"]["gql_project_ok"] = False
        r2 = self._run_eval(create=False)
        self.assertEqual(r2["checks"]["token"]["status"], "owed")

        # A successful read without authoritative scope headers does not prove write permission.
        self.stub.tokens["t-bot"]["gql_project_ok"] = True
        r3 = self._run_eval(create=False)
        self.assertFalse(r3["ok"], r3)
        self.assertEqual(r3["checks"]["token"]["status"], "owed")
        self.assertIn("write permission is unverified", r3["checks"]["token"]["detail"])
        self.assertNotIn("has project scope", r3["checks"]["token"]["detail"])
        create_owed = self._run_eval(create=True)
        self.assertEqual(create_owed["checks"]["token"]["status"], "owed")

        # Bad/revoked machine token -> FAIL
        r4 = self._run_eval(create=False, mtk="t-bad")
        self.assertEqual(r4["checks"]["token"]["status"], "FAIL")

    def test_create_refuses_unattended_and_machine_or_stranger_login(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")

        # Unattended refusal (exit 2, no API calls)
        err = io.StringIO()
        with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "dispatch"}), \
                patch.object(issues, "_common", return_value=self.common), \
                patch.object(issues, "request", side_effect=self.stub.request), \
                contextlib.redirect_stderr(err):
            rc = issues.run_setup(create=True)
        self.assertEqual(rc, 2)
        self.assertIn("refused in an unattended session", err.getvalue())
        self.assertEqual(self.stub.calls, [])

        # Machine account login refused on --create
        res_bot = self._run_eval(create=True, otk="t-bot")
        self.assertFalse(res_bot["ok"])
        self.assertEqual(res_bot["status"], "FAIL")
        self.assertIn("the machine account", res_bot["checks"]["keys"]["detail"])

        # Stranger login (not repo owner) refused on --create BEFORE creating any labels
        res_stranger = self._run_eval(create=True, otk="t-alx")
        self.assertFalse(res_stranger["ok"])
        self.assertEqual(res_stranger["status"], "FAIL")
        self.assertIn("logged in as alex, not sam", res_stranger["checks"]["keys"]["detail"])
        self.assertEqual(self.stub.repos["acme/logbook"]["labels"], [])

    def test_status_field_keeps_done_option(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        res = self._run_eval(create=True)
        self.assertTrue(res["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        status_f = next(f for f in proj["fields"]["nodes"] if f["name"] == "Status")
        opt_names = [o["name"] for o in status_f["options"]]
        for expected in ("planned", "queued", "claimed", "running", "landing", "stopped", "lost", "Done"):
            self.assertIn(expected, opt_names)
        # If Done is removed from Status, --check reports owed, and --create on a Project with items it did not
        # just make reports it owed too and leaves the field alone (a rewrite would clear every item's Status).
        proj["items"]["totalCount"] = 1
        status_f["options"] = [o for o in status_f["options"] if o["name"] != "Done"]
        chk = self._run_eval(create=False)
        self.assertEqual(chk["checks"]["fields"]["status"], "owed")
        self.assertIn("Done", chk["checks"]["fields"]["detail"])
        fix = self._run_eval(create=True)
        self.assertEqual(fix["checks"]["fields"]["status"], "owed")
        self.assertIn("UI", fix["checks"]["fields"]["detail"])
        self.assertNotIn("Done", [o["name"] for o in status_f["options"]])

    def test_machine_token_does_not_fallback_to_owner_and_verifies_login(self):
        # Write only the owner's credential in git's credential file and set GH_TOKEN to owner's token.
        (self.root / ".git-credentials").write_text("https://sam:t-own@" + "github.com\n", encoding="utf-8")
        with patch.dict(os.environ, {"HOME": str(self.root), "GH_TOKEN": "t-own"}, clear=False):
            os.environ.pop("HELM_MACHINE_TOKEN", None)
            self.assertIsNone(issues.machine_token("bot-acct"))
            # Under PLAN_NO_GH=1 (without HELM_GITHUB_API), both token helpers return None.
            with patch.dict(os.environ, {"PLAN_NO_GH": "1"}, clear=False):
                os.environ.pop("HELM_GITHUB_API", None)
                self.assertIsNone(issues.machine_token("bot-acct"))
                self.assertIsNone(issues.machine_token(None))
                self.assertIsNone(issues.owner_token("bot-acct"))
                r_nogh = issues.evaluate(create=False)
                self.assertEqual(r_nogh["status"], "owed")
                self.assertEqual(r_nogh["checks"]["token"]["status"], "owed")

        # When HELM_MACHINE_TOKEN is explicitly pointed at the owner's token, check_machine_token_scope rejects it.
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        wrong_login = self._run_eval(create=False, mtk="t-own")
        self.assertEqual(wrong_login["checks"]["token"]["status"], "FAIL")
        self.assertIn("expected machine_account bot-acct", wrong_login["checks"]["token"]["detail"])

        # When machine account token is absent on the laptop, --check reports owed (not ok from owner's GH_TOKEN).
        no_bot = self._run_eval(create=False, mtk="", extra_env={"GH_TOKEN": "t-own"})
        self.assertEqual(no_bot["checks"]["token"]["status"], "owed")

    def test_create_does_not_duplicate_project_or_write_on_invalid_keys(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._write_key("helm/ships-project", "user/sam/99")
        # Project 99 does not exist -> --create must FAIL, not create user/sam/1 or overwrite helm/ships-project.
        res_missing = self._run_eval(create=True)
        self.assertFalse(res_missing["ok"])
        self.assertEqual(res_missing["status"], "FAIL")
        self.assertEqual(res_missing["checks"]["project"]["status"], "FAIL")
        self.assertEqual(self.stub.projects, {})
        self.assertEqual((self.common.CONFIG / "helm/ships-project").read_text(encoding="utf-8").strip(), "user/sam/99")

        # Torn registry on --create refuses before creating labels or Project.
        self.common._torn = True
        self.stub.repos["acme/logbook"]["labels"].clear()
        res_torn = self._run_eval(create=True)
        self.assertFalse(res_torn["ok"])
        self.assertEqual(res_torn["status"], "FAIL")
        self.assertEqual(res_torn["checks"]["keys"]["status"], "FAIL")
        self.assertEqual(res_torn["checks"]["labels"]["status"], "FAIL")
        self.assertEqual(res_torn["checks"]["project"]["status"], "FAIL")
        self.assertEqual(self.stub.repos["acme/logbook"]["labels"], [])

    def test_org_owned_repo_and_bare_project_number(self):
        self.stub.repos["acme-org/logbook"] = {
            "id": "R_org_logbook",
            "nameWithOwner": "acme-org/logbook",
            "isPrivate": True,
            "hasIssuesEnabled": True,
            "owner": {"__typename": "Organization", "id": "O_acme", "login": "acme-org"},
            "labels": [],
        }
        self._write_key("helm/ships-repo", "acme-org/logbook")
        self._write_key("helm/issues-host", "laptop")
        res = self._run_eval(create=True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["checks"]["project"]["spec"], "org/acme-org/1")
        self.assertIn(("org", "acme-org", 1), self.stub.projects)

        # Bare number in helm/ships-project resolves against org owner in both --check and --create.
        self._write_key("helm/ships-project", "1")
        chk = self._run_eval(create=False)
        self.assertTrue(chk["ok"], chk)
        self.assertEqual(chk["checks"]["project"]["spec"], "org/acme-org/1")
        recreate = self._run_eval(create=True)
        self.assertTrue(recreate["ok"], recreate)
        self.assertEqual(recreate["checks"]["project"]["status"], "ok")
        self.assertEqual(len(self.stub.projects), 1)

    def test_label_filter_quotes_word_split_auto_add_and_named_workflows(self):
        # Comma-separated labels after a quoted label
        self.assertEqual(issues.parse_label_filter('label:"ship",job'), ({"ship", "job"}, set()))
        self.assertTrue(issues.auto_add_takes_job('label:"ship",job'))
        self.assertEqual(issues.parse_label_filter('label:"step","job"'), ({"step", "job"}, set()))
        self.assertTrue(issues.auto_add_takes_job('label:"step","job"'))
        self.assertFalse(issues.auto_add_takes_job('label:"ship","step",jobs-day'))

        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        proj = self.stub.projects[("user", "sam", 1)]

        # Enabled auto-add workflow on Project with no filter field in GraphQL and no helm/auto-add -> owed
        proj["workflows"]["nodes"].append({
            "id": "W_auto_nofilter",
            "name": "Auto-add to project",
            "number": 2,
            "enabled": True,
        })
        r_unverified = self._run_eval(create=False)
        self.assertFalse(r_unverified["ok"])
        self.assertEqual(r_unverified["checks"]["auto-add"]["status"], "owed")
        self.assertIn("<workflow name>: <filter>", r_unverified["checks"]["auto-add"]["detail"])

        # A safe bare filter still cannot vouch for a workflow by name.
        self._write_key("helm/auto-add", "is:issue label:ship,step,jobs-day")
        r_bare = self._run_eval(create=False)
        self.assertFalse(r_bare["ok"])
        self.assertEqual(r_bare["checks"]["auto-add"]["status"], "owed")

        # One named filter per line, kept whole, satisfies that workflow only.
        self._write_key("helm/auto-add", "Auto-add to project: is:issue label:ship,step,jobs-day")
        r_line_ok = self._run_eval(create=False)
        self.assertTrue(r_line_ok["ok"], r_line_ok)
        self.assertEqual(r_line_ok["checks"]["auto-add"]["status"], "ok")

        other_name = "Auto add ships"
        proj["workflows"]["nodes"].append({
            "id": "W_other", "name": other_name, "number": 3, "enabled": True,
        })
        r_other = self._run_eval(create=False)
        self.assertFalse(r_other["ok"])
        self.assertEqual(r_other["checks"]["auto-add"]["status"], "owed")
        self.assertIn(other_name, r_other["checks"]["auto-add"]["detail"])
        self.assertNotIn("Auto-add to project", r_other["checks"]["auto-add"]["detail"])

        self._write_key("helm/auto-add", "Auto-add to project: label:ship\nAuto add ships: label:step")
        r_both = self._run_eval(create=False)
        self.assertTrue(r_both["ok"], r_both)

        # Neither a record for a different name nor labels in the workflow's name excuse an enabled workflow.
        proj["workflows"]["nodes"][-1]["name"] = "Auto-add label:ship"
        r_renamed = self._run_eval(create=False)
        self.assertFalse(r_renamed["ok"])
        self.assertEqual(r_renamed["checks"]["auto-add"]["status"], "owed")
        self.assertIn("Auto-add label:ship", r_renamed["checks"]["auto-add"]["detail"])

        # A filter split one word per line (bootstrap.sh's config_values) is judged word by word:
        # `is:issue` alone takes job, so a split reads as FAIL, never as safe
        self._write_key("helm/auto-add", "is:issue\nlabel:ship,step,jobs-day")
        r_split = self._run_eval(create=False)
        self.assertEqual(r_split["checks"]["auto-add"]["status"], "FAIL")

        # Two filters on two lines are never folded into one: the second takes job
        self._write_key("helm/auto-add", "label:ship\nis:issue")
        r_two = self._run_eval(create=False)
        self.assertEqual(r_two["checks"]["auto-add"]["status"], "FAIL")

        # Named records are also independent: the second filter must not borrow the first's safe label.
        self._write_key("helm/auto-add", "Auto-add to project: label:ship\nAuto-add label:ship: is:issue")
        r_named_bad = self._run_eval(create=False)
        self.assertEqual(r_named_bad["checks"]["auto-add"]["status"], "FAIL")

        # Word-split helm/auto-add that includes `job` fails
        self._write_key("helm/auto-add", "is:issue\nlabel:ship,job")
        r_split_bad = self._run_eval(create=False)
        self.assertFalse(r_split_bad["ok"])
        self.assertEqual(r_split_bad["checks"]["auto-add"]["status"], "FAIL")

    def test_collaborator_read_by_the_machine_tokens_viewer_can_update(self):
        # GitHub's ProjectV2 has no collaborators field: the stub refuses it, as GitHub would.
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        self.assertFalse(any(path == "/graphql" and "collaborators(" in (body or {}).get("query", "")
                             for _m, path, _t, body in self.stub.calls))
        proj = self.stub.projects[("user", "sam", 1)]
        self.assertEqual(proj["_roles"], {"bot-acct": "WRITER"})

        def mutated():
            return any(path == "/graphql" and "updateProjectV2Collaborators(" in body["query"]
                       for _m, path, _t, body in self.stub.calls)

        # WRITER and ADMIN both read ok, and neither mode touches the role.
        for role in ("WRITER", "ADMIN"):
            proj["_roles"]["bot-acct"] = role
            for create in (False, True):
                with self.subTest(role=role, create=create):
                    self.stub.calls.clear()
                    res = self._run_eval(create=create)
                    self.assertEqual(res["checks"]["collaborator"]["status"], "ok", res)
                    self.assertFalse(mutated())
                    self.assertEqual(proj["_roles"]["bot-acct"], role)

        # No role: --check owes WRITER, --create grants it.
        proj["_roles"].clear()
        chk = self._run_eval(create=False)
        self.assertEqual(chk["checks"]["collaborator"]["status"], "owed")
        self.assertIn("cannot update", chk["checks"]["collaborator"]["detail"])
        made = self._run_eval(create=True)
        self.assertEqual(made["checks"]["collaborator"]["status"], "made")
        self.assertEqual(proj["_roles"], {"bot-acct": "WRITER"})

        # A machine token that cannot read the Project leaves the role unverified: owed in both modes on an
        # existing Project (it may be ADMIN), never a grant.
        proj["_roles"]["bot-acct"] = "ADMIN"
        for create in (False, True):
            with self.subTest(unread=True, create=create):
                self.stub.calls.clear()
                res = self._run_eval(create=create, mtk="t-gone")
                self.assertFalse(res["ok"], res)
                self.assertEqual(res["checks"]["collaborator"]["status"], "owed")
                self.assertIn("unverified", res["checks"]["collaborator"]["detail"])
                self.assertFalse(mutated())
                self.assertEqual(proj["_roles"]["bot-acct"], "ADMIN")

        # This invocation may grant WRITER blindly on a Project it just created (the old one closed, so
        # --create makes a new one rather than adopting it).
        (self.common.CONFIG / "helm/ships-project").unlink()
        proj["closed"] = True
        fresh = self._run_eval(create=True, mtk="t-gone")
        self.assertEqual(fresh["checks"]["collaborator"]["status"], "made", fresh)
        self.assertIn("unreadable before", fresh["checks"]["collaborator"]["detail"])
        self.assertEqual(self.stub.projects[("user", "sam", 2)]["_roles"], {"bot-acct": "WRITER"})
        self.assertEqual(proj["_roles"]["bot-acct"], "ADMIN")

    def test_a_machine_token_of_another_login_never_lowers_a_role(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        proj["_roles"]["bot-acct"] = "ADMIN"
        for create in (False, True):
            with self.subTest(create=create):
                self.stub.calls.clear()
                res = self._run_eval(create=create, mtk="t-alx")
                self.assertEqual(res["checks"]["collaborator"]["status"], "owed", res["checks"]["collaborator"])
                self.assertEqual(res["checks"]["token"]["status"], "FAIL")
                self.assertEqual(proj["_roles"]["bot-acct"], "ADMIN")
                self.assertFalse(any(path == "/graphql" and "updateProjectV2Collaborators(" in body["query"]
                                     for _m, path, _t, body in self.stub.calls))

    def test_a_private_project_unseen_by_the_machine_token(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        proj["_private"] = True
        proj["_roles"].clear()
        # With project scope, an unseen Project means no role: owed in --check, granted in --create.
        self.stub.tokens["t-bot"]["scopes"] = "repo, project"
        chk = self._run_eval(create=False)
        self.assertEqual(chk["checks"]["collaborator"]["status"], "owed")
        self.assertIn("cannot update", chk["checks"]["collaborator"]["detail"])
        # Without it, unseen is unread: owed, and no grant on an existing Project.
        self.stub.tokens["t-bot"]["scopes"] = "repo"
        unread = self._run_eval(create=True)
        self.assertEqual(unread["checks"]["collaborator"]["status"], "owed")
        self.assertIn("unverified", unread["checks"]["collaborator"]["detail"])
        self.assertEqual(proj["_roles"], {})
        self.stub.tokens["t-bot"]["scopes"] = "repo, project"
        made = self._run_eval(create=True)
        self.assertEqual(made["checks"]["collaborator"]["status"], "made")
        self.assertEqual(proj["_roles"], {"bot-acct": "WRITER"})

    def test_key_problems_survive_a_repo_that_stops_setup(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._write_key("lighthouse/hosts", "studio")
        self.stub.repos["acme/logbook"]["hasIssuesEnabled"] = False
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["keys"]["status"], "FAIL", res["checks"]["keys"])
        self.assertIn("lighthouse/hosts does not list", res["checks"]["keys"]["detail"])
        self.assertEqual(res["status"], "FAIL")

    def test_a_failed_reread_after_create_fails_and_a_rerun_repairs(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        orig = self.stub._graphql
        state = {"created": False, "fails": 0}

        def flaky(info, payload, hdrs):
            q = payload.get("query") or ""
            if "createProjectV2(" in q:
                state["created"] = True
            elif state["created"] and "projectV2(number:" in q and "viewerCanUpdate" not in q and state["fails"] < 2:
                state["fails"] += 1
                return 502, {"message": "Server Error"}, hdrs
            return orig(info, payload, hdrs)

        with patch.object(self.stub, "_graphql", side_effect=flaky):
            first = self._run_eval(create=True)
        self.assertEqual(first["checks"]["project"]["status"], "FAIL", first["checks"]["project"])
        self.assertIn("could not re-read", first["checks"]["project"]["detail"])
        self.assertFalse(first["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        self.assertEqual([v["name"] for v in proj["views"]["nodes"]], ["View 1"])
        # The rerun reads a Project with no items, so it turns View 1 into Steps and finishes the home.
        again = self._run_eval(create=True)
        self.assertTrue(again["ok"], again)
        self.assertEqual(sorted(v["name"] for v in proj["views"]["nodes"]), ["Ships", "Steps"])
        self.assertEqual([f["name"] for f in proj["fields"]["nodes"]].count("Status"), 1)
        # GitHub's own Todo survived the broken run, and the rerun cannot tell it from an owner's option: it
        # keeps it and names it in the one output the owner reads (D1-A).
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        self.assertIn("Todo", [o["name"] for o in status["options"]])
        self.assertTrue(again["checks"]["fields"]["detail"].endswith(
            "; kept: Todo — delete it in the Project if unwanted"), again["checks"]["fields"])

    def test_a_lost_create_answer_adopts_the_project_github_made(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        orig = self.stub._graphql

        def lost(info, payload, hdrs):
            st, body, h = orig(info, payload, hdrs)
            if "createProjectV2(" in (payload.get("query") or ""):
                return 0, None, {}
            return st, body, h

        with patch.object(self.stub, "_graphql", side_effect=lost):
            res = self._run_eval(create=True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(list(self.stub.projects), [("user", "sam", 1)])
        self.assertEqual((self.common.CONFIG / "helm/ships-project").read_text().strip(), "user/sam/1")
        # The verb treats it as its own: GitHub's default view became Steps.
        proj = self.stub.projects[("user", "sam", 1)]
        self.assertEqual(sorted(v["name"] for v in proj["views"]["nodes"]), ["Ships", "Steps"])

    def test_a_lost_create_answer_never_takes_an_owners_filled_project_as_its_own(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        mine = self.stub.projects[("user", "sam", 1)]
        mine["items"]["totalCount"] = 12
        status = next(f for f in mine["fields"]["nodes"] if f.get("name") == "Status")
        status["options"].append({"id": "O_mine", "name": "Mine", "color": "BLUE", "description": ""})
        (self.common.CONFIG / "helm/ships-project").unlink()
        orig = self.stub._graphql
        state = {"looks": 0}

        def lagged(info, payload, hdrs):
            q = payload.get("query") or ""
            if "projectsV2(query:" in q:
                state["looks"] += 1
                if state["looks"] == 1:   # the index has not seen the owner's Project yet
                    return 200, {"data": {"repository": {"projectsV2": {"nodes": []}}}}, hdrs
            if "createProjectV2(" in q:
                return 0, None, {}        # nothing made, the answer lost
            return orig(info, payload, hdrs)

        with patch.object(self.stub, "_graphql", side_effect=lagged):
            res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["project"]["status"], "FAIL", res["checks"]["project"])
        self.assertIn("(12 items) is already linked", res["checks"]["project"]["detail"])
        self.assertIn("Mine", [o["name"] for o in status["options"]])
        self.assertFalse((self.common.CONFIG / "helm/ships-project").exists())

    def test_a_failed_key_write_leaves_one_project_and_a_rerun_adopts_it(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        real = issues.config_write_key

        def refuse(key, value):
            if key == "helm/ships-project":
                raise OSError("Operation not permitted")
            return real(key, value)

        with patch.object(issues, "config_write_key", side_effect=refuse):
            first = self._run_eval(create=True)
        self.assertEqual(first["checks"]["project"]["status"], "FAIL", first["checks"]["project"])
        self.assertIn("user/sam/1", first["checks"]["project"]["detail"])
        again = self._run_eval(create=True)
        self.assertTrue(again["ok"], again)
        self.assertEqual(list(self.stub.projects), [("user", "sam", 1)])
        self.assertEqual((self.common.CONFIG / "helm/ships-project").read_text().strip(), "user/sam/1")

    def test_a_filled_linked_ships_project_is_the_owners_never_adopted(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        proj["items"]["totalCount"] = 12
        steps = next(v for v in proj["views"]["nodes"] if v["name"] == "Steps")
        steps["filter"] = "label:step is:open"
        (self.common.CONFIG / "helm/ships-project").unlink()
        self.stub.calls.clear()
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["project"]["status"], "FAIL", res["checks"]["project"])
        self.assertIn("(12 items) is already linked", res["checks"]["project"]["detail"])
        self.assertIn("user/sam/1", res["checks"]["project"]["detail"])
        self.assertFalse((self.common.CONFIG / "helm/ships-project").exists())
        self.assertFalse(any("mutation" in b.get("query", "") for _m, _p, _t, b in self.stub.calls if isinstance(b, dict)))
        self.assertEqual(steps["filter"], "label:step is:open")
        self.assertEqual(len(self.stub.projects), 1)
        # Archived items count too: an item-less view of a Project with archived ones is still the owner's.
        proj["items"]["totalCount"] = 0
        proj["_archived"] = 3
        again = self._run_eval(create=True)
        self.assertIn("(3 items) is already linked", again["checks"]["project"]["detail"])
        # Emptied for good, it reads as an earlier run's and is adopted, said so.
        proj["_archived"] = 0
        adopted = self._run_eval(create=True)
        self.assertTrue(adopted["ok"], adopted)
        self.assertIn("adopted", adopted["checks"]["project"]["detail"])

    def test_a_lookup_refused_for_scope_names_the_refresh(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.stub.tokens["t-own"]["gql_project_ok"] = False
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["project"]["status"], "FAIL", res["checks"]["project"])
        self.assertIn("gh auth refresh -s project", res["checks"]["project"]["detail"])
        self.assertEqual(self.stub.projects, {})

    def test_two_linked_ships_projects_fail_and_create_nothing(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        (self.common.CONFIG / "helm/ships-project").unlink()
        self.assertTrue(self._run_eval(create=True)["ok"])   # adopts project 1, never a second
        self.assertEqual(len(self.stub.projects), 1)
        dup = dict(self.stub.projects[("user", "sam", 1)], id="PVT_9", number=9)
        self.stub.projects[("user", "sam", 9)] = dup
        (self.common.CONFIG / "helm/ships-project").unlink()
        self.stub.calls.clear()
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["project"]["status"], "FAIL", res["checks"]["project"])
        self.assertIn("1, 9", res["checks"]["project"]["detail"])
        self.assertFalse(any("createProjectV2(" in b.get("query", "") for _m, _p, _t, b in self.stub.calls
                             if isinstance(b, dict)))
        self.assertEqual(len(self.stub.projects), 2)

    def test_a_multi_select_status_is_named_not_owed(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        status.update({"__typename": "ProjectV2MultiSelectField", "dataType": "MULTI_SELECT"})
        status.pop("options", None)
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["fields"]["status"], "FAIL", res["checks"]["fields"])
        self.assertIn("MULTI_SELECT", res["checks"]["fields"]["detail"])

    def test_a_comment_line_in_auto_add_is_a_record_as_the_core_reads_it(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        self._write_key("helm/auto-add", "# ship cards\nAuto-add to project: is:issue label:ship")
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["auto-add"]["status"], "FAIL", res["checks"]["auto-add"])
        self.assertIn("# ship cards", res["checks"]["auto-add"]["detail"])

    def test_a_created_project_takes_its_lone_default_view_whatever_its_shape(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        orig = self.stub._graphql

        def board_default(info, payload, hdrs):
            st, body, h = orig(info, payload, hdrs)
            if "createProjectV2(" in (payload.get("query") or ""):
                view = self.stub.projects[("user", "sam", 1)]["views"]["nodes"][0]
                view["name"], view["layout"] = "Board", "BOARD_LAYOUT"
            return st, body, h

        with patch.object(self.stub, "_graphql", side_effect=board_default):
            res = self._run_eval(create=True)
        self.assertTrue(res["ok"], res)
        self.assertIn("from 'Board'", res["checks"]["views"]["detail"])
        # The created run's own rewrite leaves helm's options alone, and names nothing kept.
        self.assertNotIn("kept:", res["checks"]["fields"]["detail"])
        proj = self.stub.projects[("user", "sam", 1)]
        self.assertEqual(sorted(v["name"] for v in proj["views"]["nodes"]), ["Ships", "Steps"])
        # The same shape on an item-less Project this run did not create is the owner's: FAIL, never renamed.
        steps = next(v for v in proj["views"]["nodes"] if v["name"] == "Steps")
        steps.update({"name": "Board", "layout": "BOARD_LAYOUT", "filter": None})
        again = self._run_eval(create=True)
        self.assertEqual(again["checks"]["views"]["status"], "FAIL", again["checks"]["views"])
        self.assertEqual(steps["name"], "Board")

    def test_create_rewrites_a_required_view_that_would_show_jobs(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        ships = next(v for v in proj["views"]["nodes"] if v["name"] == "Ships")
        ships["filter"] = "is:open"
        chk = self._run_eval(create=False)
        self.assertEqual(chk["checks"]["views"]["status"], "FAIL")
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["views"]["status"], "made", res["checks"]["views"])
        self.assertEqual(ships["filter"], "label:ship")
        # An extra view that would show jobs still fails, and says how to fix it.
        proj["views"]["nodes"].append({"id": "V_9", "name": "All", "number": 9, "layout": "TABLE_LAYOUT",
                                       "filter": None, "visibleFieldIds": []})
        extra = self._run_eval(create=True)
        self.assertEqual(extra["checks"]["views"]["status"], "FAIL")
        self.assertIn("set its filter or delete it", extra["checks"]["views"]["detail"])

    def test_an_itemless_project_keeps_the_owners_status_options_and_views(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        self.assertEqual(proj["items"]["totalCount"], 0)
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        status["options"] = [o for o in status["options"] if o["name"] != "lost"] + [
            {"id": "O_blk", "name": "Blocked", "color": "RED"}]
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["fields"]["status"], "made", res["checks"]["fields"])
        names = [o["name"] for o in status["options"]]
        self.assertIn("lost", names)
        self.assertIn("Blocked", names)

        def view_writes():
            return [body["variables"]["input"] for _m, path, _t, body in self.stub.calls
                    if path == "/graphql" and "updateProjectV2View(" in body["query"]]

        # Steps gone and the owner's unfiltered board beside it: never renamed, FAIL before any write.
        proj["views"]["nodes"] = [v for v in proj["views"]["nodes"] if v["name"] != "Steps"]
        proj["views"]["nodes"].append({"id": "V_r", "name": "Roadmap", "number": 7, "layout": "BOARD_LAYOUT",
                                       "filter": None, "visibleFieldIds": []})
        self.stub.calls.clear()
        road = self._run_eval(create=True)
        self.assertEqual(road["checks"]["views"]["status"], "FAIL", road["checks"]["views"])
        self.assertEqual(view_writes(), [])
        self.assertEqual(next(v for v in proj["views"]["nodes"] if v["id"] == "V_r")["name"], "Roadmap")
        # GitHub's own View 1 beside another unfiltered view: still FAIL, still no write.
        proj["views"]["nodes"].append({"id": "V_d", "name": "View 1", "number": 8, "layout": "TABLE_LAYOUT",
                                       "filter": None, "visibleFieldIds": []})
        self.stub.calls.clear()
        two = self._run_eval(create=True)
        self.assertEqual(two["checks"]["views"]["status"], "FAIL")
        self.assertEqual(view_writes(), [])
        # View 1 alone becomes Steps.
        proj["views"]["nodes"] = [v for v in proj["views"]["nodes"] if v["id"] != "V_r"]
        one = self._run_eval(create=True)
        self.assertEqual(one["checks"]["views"]["status"], "made", one["checks"]["views"])
        self.assertIn("from 'View 1'", one["checks"]["views"]["detail"])

    def test_a_renamed_auto_add_workflow_is_owed_until_recorded(self):
        # A duplicated auto-add workflow takes any name; only the known built-ins that add nothing pass.
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        self.stub.tokens["t-bot"]["scopes"] = "repo, project"
        proj = self.stub.projects[("user", "sam", 1)]
        for name in ("Item reopened", "Pull request merged", "Auto-archive items"):
            proj["workflows"]["nodes"].append({"id": "W_" + name, "name": name, "number": 9, "enabled": True})
        self.assertTrue(self._run_eval(create=False)["ok"])
        proj["workflows"]["nodes"].append({"id": "W_intake", "name": "Ships intake", "number": 10, "enabled": True})
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["auto-add"]["status"], "owed")
        self.assertIn("Ships intake", res["checks"]["auto-add"]["detail"])
        self._write_key("helm/auto-add", "Ships intake: is:issue label:ship")
        self.assertTrue(self._run_eval(create=False)["ok"])
        # A record names the workflow in any case, as the built-ins are matched.
        self._write_key("helm/auto-add", "ships INTAKE: is:issue label:ship")
        self.assertTrue(self._run_eval(create=False)["ok"])
        self._write_key("helm/auto-add", "Ships intake: is:issue label:queued")
        self.assertEqual(self._run_eval(create=False)["checks"]["auto-add"]["status"], "FAIL")

    def test_sub_issue_auto_add_fail_names_the_fix(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        self.stub.projects[("user", "sam", 1)]["workflows"]["nodes"].append(
            {"id": "W_sub", "name": "Auto-add sub-issues to project", "number": 3, "enabled": True})
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["auto-add"]["status"], "FAIL")
        self.assertIn("turn it off", res["checks"]["auto-add"]["detail"])

    def test_project_read_without_data_is_an_error_not_missing(self):
        parsed = issues.parse_project_spec("user/sam/1")
        for answer in ((502, {"message": "Server Error"}), (200, {"message": "odd"}), (200, {"data": None})):
            with self.subTest(answer=answer), patch.object(issues, "graphql", return_value=answer):
                proj, state, _why = issues.fetch_project(parsed, "t-own")
                self.assertIsNone(proj)
                self.assertEqual(state, "error")

    def test_bare_project_number_without_ships_repo_is_owed(self):
        self._write_key("helm/ships-project", "3")
        self._write_key("helm/issues-host", "laptop")
        res = self._run_eval(create=False)
        self.assertEqual(res["checks"]["keys"]["status"], "owed", res["checks"]["keys"])
        self.assertIn("a bare number needs helm/ships-repo", res["checks"]["keys"]["detail"])
        self.assertEqual(res["checks"]["project"]["status"], "owed")

    def test_auto_add_label_clauses_match_the_same_job(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        self.stub.projects[("user", "sam", 1)]["workflows"]["nodes"].append({
            "id": "W_auto", "name": "Auto-add to project", "number": 2, "enabled": True,
        })
        filters = (
            ("label:ship label:running", "ok"),
            ("label:ship label:queued", "ok"),
            ("label:ship,queued", "FAIL"),
            ("label:ship,running", "FAIL"),
            ('label:"ship","step" label:"running"', "ok"),
            ("label:job label:queued", "FAIL"),
            ("label:job,ship label:running", "FAIL"),
            ("label:queued label:running", "ok"),
            ("label:job label:running -label:running", "ok"),
            ("label:job label:running,queued -label:running", "FAIL"),
            ("is:issue no:label", "ok"),
            ("no:label", "ok"),
            ("is:issue NO:LABEL label:job", "ok"),
            ("is:issue no:assignee label:job", "FAIL"),
            ("is:issue -no:label label:job", "FAIL"),
            ("is:issue no:labelled label:job", "FAIL"),
            ('label:job assignee:"contains no:label text"', "FAIL"),
            ('label:job title:"contains label:ship text"', "FAIL"),
            ('label:job title:"contains is:pr text"', "FAIL"),
            ("label:job title:'contains label:ship text'", "FAIL"),
            ("label:job title:'contains is:pr text'", "FAIL"),
            ('label:job -label:"needs is:pr check"', "FAIL"),
        )
        for filt, expected in filters:
            self._write_key("helm/auto-add", "Auto-add to project: " + filt)
            for create in (False, True):
                with self.subTest(filter=filt, create=create):
                    result = self._run_eval(create=create)
                    self.assertEqual(result["checks"]["auto-add"]["status"], expected, result)
                    self.assertEqual(result["ok"], expected == "ok", result)

    def test_seeded_and_existing_hosts_share_fleet_validation(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        for source, candidate in (("local", "laptop"), ("ops", "buildbox")):
            host_key = self.common.CONFIG / "helm/issues-host"
            if host_key.exists():
                host_key.unlink()
            if source == "ops":
                self._write_key("lighthouse/ops-host", candidate)
            self._write_key("lighthouse/hosts", "yard")
            before = {str(p.relative_to(self.common.CONFIG)): p.read_bytes()
                      for p in self.common.CONFIG.rglob("*") if p.is_file()}
            self.stub.calls.clear()
            with self.subTest(source=source, eligible=False):
                result = self._run_eval(create=True)
                self.assertFalse(result["ok"], result)
                self.assertEqual(result["checks"]["keys"]["status"], "FAIL")
                self.assertIn("lighthouse/hosts does not list", result["checks"]["keys"]["detail"])
                self.assertIn(candidate, result["checks"]["keys"]["detail"])
                self.assertFalse(host_key.exists())
                self.assertEqual(before, {str(p.relative_to(self.common.CONFIG)): p.read_bytes()
                                          for p in self.common.CONFIG.rglob("*") if p.is_file()})
                self.assertFalse(any(method != "GET" and (path != "/graphql" or "mutation" in body["query"])
                                     for method, path, _tok, body in self.stub.calls))

            with self.subTest(source=source, eligible=True):
                self._write_key("lighthouse/hosts", "yard\n" + candidate)
                result = self._run_eval(create=True)
                self.assertTrue(result["ok"], result)
                self.assertEqual(host_key.read_text().strip(), candidate)
                self.assertTrue(self._run_eval(create=False)["ok"])

    def test_job_judges_edges(self):
        # a state label in a positive filter takes job issues (each carries its state's label)
        self.assertTrue(issues.auto_add_takes_job("is:issue label:queued"))
        # pull requests alone take no issue
        self.assertFalse(issues.auto_add_takes_job("is:pr"))
        self.assertFalse(issues.auto_add_takes_job("-is:issue"))
        self.assertFalse(issues.auto_add_takes_job("is:pr is:issue"))
        self.assertTrue(issues.auto_add_takes_job("is:issue,pr label:job"))
        self.assertTrue(issues.auto_add_takes_job("is:pr,issue label:job"))
        self.assertTrue(issues.auto_add_takes_job("is:issue -label:ship"))
        self.assertFalse(issues.auto_add_takes_job("is:issue label:queued -label:job"))
        # a view is judged by its filter, never its name
        self.assertFalse(issues.view_targets_job({"name": "Jobs", "filter": "label:jobs-day"}))
        self.assertTrue(issues.view_targets_job({"name": "Jobs"}))
        self.assertTrue(issues.view_targets_job({"name": "Days", "filter": "label:job"}))
        self.assertEqual(issues.auto_add_records(["label:ship", " is:issue ", "", " Auto-add to project: label:step "]),
                         [(None, "label:ship"), (None, "is:issue"), ("Auto-add to project", "label:step")])

    def test_closed_project_is_owed(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self._run_eval(create=True)
        proj = self.stub.projects[("user", "sam", 1)]
        proj["closed"] = True
        chk = self._run_eval(create=False)
        self.assertFalse(chk["ok"])
        self.assertEqual(chk["checks"]["project"]["status"], "owed")
        self.assertIn("closed", chk["checks"]["project"]["detail"])
        n_views = len(proj["views"]["nodes"])
        again = self._run_eval(create=True)
        self.assertEqual(again["checks"]["project"]["status"], "owed")
        self.assertEqual(len(self.stub.projects), 1)
        self.assertEqual(len(proj["views"]["nodes"]), n_views)

    def test_archived_items_keep_a_project_from_reading_item_less(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        self.assertTrue(self._run_eval(create=True)["ok"])
        proj = self.stub.projects[("user", "sam", 1)]
        # Auto-archive emptied the Project: no item reads unarchived, three archived ones hold a Status.
        proj["_archived"] = 3
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        status["options"] = [o for o in status["options"] if o["name"] != "lost"]
        before = [dict(o) for o in status["options"]]
        self.stub.calls.clear()
        res = self._run_eval(create=True)
        self.assertEqual(res["checks"]["fields"]["status"], "owed", res["checks"]["fields"])
        self.assertIn("lost", res["checks"]["fields"]["detail"])
        self.assertEqual(status["options"], before)
        self.assertEqual([1 for _m, path, _t, body in self.stub.calls
                          if path == "/graphql" and "updateProjectV2Field(" in body["query"]], [])

    def test_create_never_rewrites_an_existing_status_field(self):
        self._write_key("helm/ships-repo", "acme/logbook")
        self._write_key("helm/issues-host", "laptop")
        first = self._run_eval(create=True)
        self.assertTrue(first["ok"], first)
        proj = self.stub.projects[("user", "sam", 1)]
        proj["items"]["totalCount"] = 3
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        # the owner's own option stays, and one of ours is missing
        status["options"] = [o for o in status["options"] if o["name"] != "lost"] + [
            {"id": "O_mine", "name": "Todo", "color": "GRAY"}]
        before = json.loads(json.dumps(status["options"]))
        again = self._run_eval(create=True)
        self.assertEqual(again["checks"]["fields"]["status"], "owed")
        self.assertIn("lost", again["checks"]["fields"]["detail"])
        status = next(f for f in proj["fields"]["nodes"] if f.get("name") == "Status")
        self.assertEqual(status["options"], before)

    def test_keys_validation_and_torn_registry(self):
        self._write_key("helm/ships-repo", "not-a-slug")
        self._write_key("helm/ships-project", "invalid-spec")
        self._write_key("helm/issues-host", "badhost")
        self._write_key("lighthouse/hosts", "laptop\nyard")
        self.common._torn = True
        res = self._run_eval(create=False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["checks"]["keys"]["status"], "FAIL")
        detail = res["checks"]["keys"]["detail"]
        self.assertIn("registry repos.json cannot be read", detail)
        self.assertIn("helm/ships-repo", detail)
        self.assertIn("helm/ships-project", detail)
        self.assertIn("lighthouse/hosts does not list", detail)

    def test_cli_over_loopback_http(self):
        stub = self.stub

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

            def _handle(self, method):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw) if raw else None
                st, data, hdrs = stub.request(method, "http://127.0.0.1" + self.path, dict(self.headers), body)
                self.send_response(st)
                self.send_header("Content-Type", "application/json")
                for k, v in hdrs.items():
                    self.send_header(k, v)
                self.end_headers()
                if data is not None:
                    self.wfile.write(json.dumps(data).encode("utf-8"))

            def log_message(self, *_args):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            self._write_key("helm/ships-repo", "acme/logbook")
            self._write_key("helm/issues-host", "laptop")
            reg_path = self.root / "repos.json"
            reg_path.write_text(json.dumps({"machine_account": "bot-acct", "repos": {}, "scopes": {}}))
            env = dict(os.environ,
                       REGATTA_CONFIG=str(self.common.CONFIG),
                       CLAUDE_REPOS_JSON=str(reg_path),
                       HOME=str(self.root),
                       HELM_GITHUB_API="http://127.0.0.1:%d" % port,
                       HELM_OWNER_TOKEN="t-own",
                       HELM_MACHINE_TOKEN="t-bot")
            for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
                      "CLAUDE_HOOK_NO_GITHUB", "PLAN_NO_GH"):
                env.pop(k, None)

            cp_create = subprocess.run([sys.executable, str(LIBEXEC / "helm"), "issues", "setup", "--create"],
                                       env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(cp_create.returncode, 0, cp_create.stderr or cp_create.stdout)
            self.assertIn("helm issues setup: made", cp_create.stdout)

            cp_check = subprocess.run([sys.executable, str(LIBEXEC / "helm"), "issues", "setup", "--check", "--json"],
                                      env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(cp_check.returncode, 0, cp_check.stderr or cp_check.stdout)
            out = json.loads(cp_check.stdout)
            self.assertTrue(out["ok"])
            self.assertEqual(out["status"], "ok")
        finally:
            srv.shutdown()
            srv.server_close()


class TestRedirect(unittest.TestCase):
    def test_a_redirect_is_the_answer(self):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def answer(self):
                seen.append((self.command, self.path))
                self.send_response(200 if self.path == "/new" else 301)
                if self.path != "/new":
                    self.send_header("Location", "/new")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")
            do_GET = do_POST = do_PATCH = answer

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with patch.dict(os.environ, {"HELM_GITHUB_API": "http://127.0.0.1:%d" % srv.server_port}):
                base = "http://127.0.0.1:%d/old" % srv.server_port
                got = [issues.request(m, base, {}, {} if m != "GET" else None)[0] for m in ("POST", "PATCH", "GET")]
            self.assertEqual(got, [301, 301, 301])
            self.assertEqual(seen, [("POST", "/old"), ("PATCH", "/old"), ("GET", "/old")])
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
