#!/usr/bin/env python3
"""A stand-in for `gh api` as helm's ask calls it through ASK_GH_API: `<prog> api --method M PATH --input -`, the JSON
body on stdin, the reply JSON on stdout. It holds one repository's issues in GH_STUB_STATE (a JSON file) and appends each
call to GH_STUB_CALLS, and it refuses what the real gh or GitHub would: any other argument shape (gh's `unknown flag`),
a method the REST API has no route for here, a query parameter the issues list does not take, a GET with a body, a body
field the endpoint does not take, an issue or a repository that does not exist (`Not Found (HTTP 404)`), each as gh does,
on stderr with exit 1. Two refusals are stricter than gh and GitHub, on purpose: only the `--method` spelling ask uses
(gh also takes `-X`), and a query parameter the list does not take (GitHub ignores one). `refuse_patch` in the state
makes every state change a 403 (and `number_from` is the lowest number a new issue takes), as a token that may comment but not close gets. An issue answers as GitHub's does:
`comments` a count (the state file keeps the comments themselves, read through /comments), and a state change sets its
`state_reason` (`completed` on a close, `reopened` on a reopen) and adds a `closed` or `reopened` row to /events, its
`actor` the caller. The caller is GH_STUB_LOGIN: GET /user answers it, and an issue and a comment name it as their `user`. A call holds a lock on
the state file from its read to its write, so two writers' calls interleave and never lose one another's. Every name is
synthetic."""
import fcntl
import json
import os
import re
import sys
from urllib.parse import parse_qsl, urlsplit

REPO = os.environ.get("GH_STUB_REPO", "owner/logbook")
LIST_KEYS = {"state", "labels", "per_page", "page", "sort", "direction", "since"}
PATCH_KEYS = {"title", "body", "state", "state_reason", "labels", "assignees", "milestone"}
CREATE_KEYS = {"title", "body", "labels", "assignees", "milestone"}


def shown(it):
    """ISSUE as GitHub answers it: its comments a count, its events left to /events."""
    out = {k: v for k, v in it.items() if k != "events"}
    out["comments"] = len(it.get("comments") or [])
    return out


def die(msg, code=1):
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def main(argv):
    with open(os.environ["GH_STUB_STATE"] + ".lock", "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        answer(argv)


def answer(argv):
    me = {"login": os.environ.get("GH_STUB_LOGIN", "acct-machine")}
    if len(argv) != 6 or argv[0] != "api" or argv[1] != "--method" or argv[4:] != ["--input", "-"]:
        die("unknown flag or argument shape: %s" % " ".join(argv))
    method, path = argv[2], argv[3]
    if method not in ("GET", "POST", "PATCH"):
        die("gh: Not Found (HTTP 404)")
    raw = sys.stdin.read()
    try:
        body = json.loads(raw) if raw.strip() else {}
    except ValueError:
        die("failed to parse JSON body")
    with open(os.environ["GH_STUB_CALLS"], "a") as f:
        f.write(json.dumps({"method": method, "path": path, "body": body}, sort_keys=True) + "\n")
    st_path = os.environ["GH_STUB_STATE"]
    with open(st_path) as f:
        st = json.load(f)
    issues = st.setdefault("issues", {})
    u = urlsplit(path)
    m = re.fullmatch(r"/repos/([^/]+/[^/]+)/issues/comments/(\d+)", u.path)
    if u.path == "/user" and method == "GET" and not body:
        print(json.dumps(me))
        return
    if m and m.group(1) == REPO and method in ("GET", "PATCH"):
        found = [c for it in issues.values() for c in it.get("comments") or [] if c.get("id") == int(m.group(2))]
        if not found:
            die("gh: Not Found (HTTP 404)")
        if method == "GET":
            print(json.dumps(found[0]))
            return
        if set(body) != {"body"} or not isinstance(body["body"], str) or not body["body"]:
            die("gh: Validation Failed (HTTP 422)")
        found[0]["body"] = body["body"]
        with open(st_path, "w") as f:
            json.dump(st, f)
        print(json.dumps(found[0]))
        return
    m = re.fullmatch(r"/repos/([^/]+/[^/]+)/issues(?:/(\d+)(/comments|/events|/labels)?)?", u.path)
    if not m or m.group(1) != REPO:
        die("gh: Not Found (HTTP 404)")
    num, sub = m.group(2), m.group(3)
    comments, events = sub == "/comments", sub == "/events"
    if method == "GET" and body:
        die("a GET takes no body here")
    if num is None:
        if method == "GET":
            q = dict(parse_qsl(u.query, keep_blank_values=True))
            if set(q) - LIST_KEYS or q.get("state", "open") not in ("open", "closed", "all"):
                die("gh: Validation Failed (HTTP 422)")
            per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
            if not 1 <= per <= 100 or page < 1:
                die("gh: Validation Failed (HTTP 422)")
            rows = [x for _, x in sorted(issues.items(), key=lambda kv: -int(kv[0]))
                    if q.get("state", "open") in ("all", x["state"])
                    and (not q.get("labels") or q["labels"] in x.get("labels", []))]
            print(json.dumps([shown(x) for x in rows[(page - 1) * per:page * per]]))
            return
        if method != "POST" or set(body) - CREATE_KEYS or not isinstance(body.get("title"), str) or not body["title"]:
            die("gh: Validation Failed (HTTP 422)")
        n = str(max([int(k) for k in issues] + [st.get("number_from", 1) - 1]) + 1)
        issues[n] = {"number": int(n), "title": body["title"], "body": body.get("body") or "", "state": "open",
                     "labels": list(body.get("labels") or []), "user": me, "created_at": st.get("now") or "2026-11-23T00:00:00Z",
                     "comments": []}
        out = shown(issues[n])
    else:
        if num not in issues:
            die("gh: Not Found (HTTP 404)")
        it = issues[num]
        if comments and method == "GET":
            q = dict(parse_qsl(u.query, keep_blank_values=True))
            if set(q) - {"per_page", "page", "since"}:
                die("gh: Validation Failed (HTTP 422)")
            per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
            print(json.dumps(it["comments"][(page - 1) * per:page * per]))
            return
        if events:
            q = dict(parse_qsl(u.query, keep_blank_values=True))
            if method != "GET" or set(q) - {"per_page", "page"}:
                die("gh: Not Found (HTTP 404)" if method != "GET" else "gh: Validation Failed (HTTP 422)")
            per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
            print(json.dumps((it.get("events") or [])[(page - 1) * per:page * per]))
            return
        if sub == "/labels":   # adds, never replaces, and answers the issue's labels; `refuse_label` in the state: a 403
            if method != "POST" or set(body) != {"labels"} or not isinstance(body["labels"], list) or not body["labels"]:
                die("gh: Not Found (HTTP 404)" if method != "POST" else "gh: Validation Failed (HTTP 422)")
            if st.get("refuse_label"):
                die("gh: Resource not accessible by integration (HTTP 403)")
            it["labels"] += [x for x in body["labels"] if x not in it["labels"]]
            out = [{"name": x} for x in it["labels"]]
        elif comments:
            if method != "POST" or set(body) != {"body"} or not isinstance(body["body"], str) or not body["body"]:
                die("gh: Validation Failed (HTTP 422)")
            ids = [c.get("id") or 0 for x in issues.values() for c in x.get("comments") or []]
            it["comments"].append({"id": max(ids + [0]) + 1, "body": body["body"], "user": me,
                                   "created_at": st.get("now") or "2026-11-23T00:00:00Z"})
            out = it["comments"][-1]
        elif method == "GET":
            out = shown(it)
        elif method == "PATCH":
            if st.get("refuse_patch"):
                die("gh: Resource not accessible by integration (HTTP 403)")
            if not body or set(body) - PATCH_KEYS or body.get("state", "open") not in ("open", "closed"):
                die("gh: Validation Failed (HTTP 422)")
            was = it["state"]
            it.update(body)
            if it["state"] != was:
                it["state_reason"] = body.get("state_reason") or ("completed" if it["state"] == "closed" else "reopened")
                ids = [e.get("id") or 0 for x in issues.values() for e in x.get("events") or []]
                it.setdefault("events", []).append({"id": max(ids + [0]) + 1, "actor": me,
                                                    "event": "closed" if it["state"] == "closed" else "reopened",
                                                    "created_at": st.get("now") or "2026-11-23T00:00:00Z"})
            out = shown(it)
        else:
            die("gh: Not Found (HTTP 404)")
    with open(st_path, "w") as f:
        json.dump(st, f)
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1:])
