"""A GitHub of folders for test_build.py: `gh api` when called so, else wharf's real github-repo over the same answers.

$FORGE_STUB holds state.json and git/<owner>/<name>.git. Two credentials: the organization's token sees its own
organization alone, as a fine-grained one does; any other is the controller's and sees production alone.
"""
import base64
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(os.environ["FORGE_STUB"])
ORG, TOKEN = "qz-env", "org-tok"


def git(slug, *args):
    return subprocess.run(["git", "--git-dir=" + str(ROOT / "git" / (slug + ".git")), *args], capture_output=True,
                          text=True, timeout=60)


def reads(state, slug, inner):
    """GET below one repository, by what its bare folder holds."""
    main = git(slug, "rev-parse", "-q", "--verify", "refs/heads/main").stdout.strip()
    if inner.startswith(("branches/", "labels")):   # a free organization's private repository takes no protection
        return (403, None) if inner.endswith("protection") else (404, None)
    if not main:   # an empty repository, or one whose commits are on another branch
        held = git(slug, "for-each-ref").stdout.strip()
        return (200, []) if held and inner == "commits" else (404 if held else 409, None)
    if inner == "git/ref/heads/main":
        return 200, dict(object=dict(sha=main))
    if inner == "commits":
        return 200, [dict(sha=main)]
    if inner.startswith("commits/"):
        return (200, dict(sha=main)) if git(slug, "cat-file", "-e", inner[8:]).returncode == 0 else (422, None)
    if inner == "git/trees/main":
        names = git(slug, "ls-tree", "-r", "--name-only", "main").stdout.splitlines()
        return 200, dict(truncated=False, tree=[dict(path=n, type="blob") for n in names])
    assert inner.startswith("contents/"), inner
    return 200, dict(content=base64.b64encode(git(slug, "show", "main:" + inner[9:]).stdout.encode()).decode())


def answer(token, method, path, body=None):
    state = json.loads((ROOT / "state.json").read_text())
    path = path.lstrip("/").split("?")[0]
    with open(ROOT / "calls", "a") as f:
        f.write("%s %s %s\n" % ("org" if token == TOKEN else "controller", method, path))
    org = token == TOKEN
    try:
        if path == "user":
            return 200, dict(login="qz-machine")
        if path == "orgs/" + ORG:
            return 200, dict(login=ORG)
        if path == "orgs/%s/repos" % ORG and method == "POST" and org:
            slug = ORG + "/" + body["name"]
            if state.get("fail_create") == body["name"]:
                del state["fail_create"]   # once
                return state.get("fail_code", 502), None
            assert slug not in state["repos"], slug
            state["next"] += 1
            state["repos"][slug] = dict(id=state["next"], private=body["private"], 
                                       created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(ROOT / "git" / (slug + ".git"))], check=True)
        else:
            m = re.fullmatch(r"repos/([^/]+/[^/]+)(?:/(.+))?", path)
            slug = m.group(1) if m else ""
            if slug not in state["repos"] or (org != slug.startswith(ORG + "/") and not (org and state.get("wide"))):
                return (403 if state.get("limited") and org else 404), None
            if org and slug in state.get("silent", ()):
                return 502, None
            if org and slug in state.get("blind", ()):   # a token that no longer covers it
                return 404, None
            if m.group(2):
                return (201, {}) if method == "POST" else reads(state, slug, m.group(2))
            if method == "DELETE":
                if state.get("no_deletes"):
                    return 403, None
                if state.get("delete_lies") == slug:
                    return 404, None
                del state["repos"][slug]
                shutil.rmtree(ROOT / "git" / (slug + ".git"))
                return 204, None
            if method == "PATCH":
                state["repos"][slug].update(body)
        row = dict(state["repos"][slug], full_name=slug, has_issues=True, permissions=dict(admin=org, push=org),
                   size=0, clone_url="https://github.com/%s.git" % slug)
        return 201 if method == "POST" else 200, row
    finally:
        (ROOT / "state.json").write_text(json.dumps(state))


def gh(argv):
    assert argv[0] == "api" and argv[2] == "--method" and len(argv) == 4, argv
    code, got = answer(os.environ.get("GH_TOKEN"), argv[3], argv[1])
    if code < 300:
        print(json.dumps(got) if got is not None else "")
        return 0
    limited = code == 403 and json.loads((ROOT / "state.json").read_text()).get("limited")
    sys.stderr.write("gh: %s (HTTP %d)\n" % ("API rate limit exceeded" if limited else "refused", code))
    return 1


def github_repo():
    loader = importlib.machinery.SourceFileLoader("github_repo", os.environ["REAL_GITHUB_REPO"])
    tool = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(tool)
    tool.common.api = lambda method, path, body=None, tok=None, timeout=15: answer(tok, method, path, body)
    tool.PUSH_TIMEOUT_S = int(os.environ.get("STUB_PUSH_S", tool.PUSH_TIMEOUT_S))
    tool.main()


if __name__ == "__main__":
    sys.exit(gh(sys.argv[1:]) if sys.argv[1:2] == ["api"] else github_repo())
