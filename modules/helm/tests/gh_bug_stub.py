#!/usr/bin/env python3
"""A stand-in for `gh api` as helm's ask calls it through ASK_GH_API — `<prog> api --method M PATH --input -`, the JSON
body on stdin, the reply JSON on stdout — for the quiet bug writer (issue_open's op road, issue_comment) and wharf's
`todo-md route --check|file|drain`. It holds one or more repositories in GH_STUB_STATE (a JSON file) and appends each
call to GH_STUB_CALLS. It refuses what the real gh or GitHub would, each on stderr with exit 1: any other argument
shape (gh's `unknown flag`), a method with no route here, a query parameter a list does not take, a GET with a body, a
body field the endpoint does not take, a repository, issue or comment that does not exist (`Not Found (HTTP 404)`).
Two refusals are stricter than gh, on purpose: only the `--method` spelling ask uses (gh also takes `-X`), and an
unknown query parameter (GitHub ignores one).

State keys beside `repos`: `lose_create` (a count: that many creates are made and then answered as a network error
is, exit 1 and nothing on stdout — the lost reply), `fail_create` (a count: refused before anything is made, HTTP 502),
`fail_list` (a count: list reads refused, HTTP 502, once `fail_list_skip` reads have passed), `now` (the time every write stamps; the clock's when absent), `lose_comment` and `fail_comment` (as the two
for creates, for a comment's post), `fail_search` (search reads refused), `search_lag` (issue numbers the search
index has not caught up with), `deny_comment_edit` (every comment's edit answers a bare HTTP 403, as the REST road words it), `patch_404` (a count: a comment's edit answers 404 though the list still holds it,
as for a token that may read it and not edit it). `/search/issues` takes only the query ask's issue_search sends, and
todo-md's S24 one (`… is:open label:bug in:title (a OR b)`: open bugs whose title holds any word, best match first;
`search_foreign`, a slug, names another repository on each hit; `fail_or_search`, a count, refuses that one alone). A list honours `state`,
`labels`, `since` (an issue's `updated_at` at or after it), `sort`/`direction` (created, newest first by default) and
the pages. Every name is synthetic."""
import datetime
import json
import os
import re
import sys
from urllib.parse import parse_qsl, unquote, urlsplit

LIST_KEYS = {"state", "labels", "per_page", "page", "sort", "direction", "since"}
CREATE_KEYS = {"title", "body", "labels", "assignees", "milestone"}
PATCH_ISSUE_KEYS = {"state", "state_reason", "labels", "title", "body"}


def die(msg, code=1):
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def count_down(st, k):
    n = int(st.get(k) or 0)
    if n > 0:
        st[k] = n - 1
        return True
    return False


def main(argv):
    if len(argv) != 6 or argv[0] != "api" or argv[1] != "--method" or argv[4:] != ["--input", "-"]:
        die("unknown flag or argument shape: %s" % " ".join(argv))
    method, path = argv[2], argv[3]
    if method not in ("GET", "POST", "PATCH", "DELETE"):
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
    now = st.get("now") or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if method == "GET" and body:
        die("a GET takes no body here")
    u = urlsplit(path)
    q = dict(parse_qsl(u.query, keep_blank_values=True))
    if u.path == "/search/issues":                  # search: `repo:o/r is:issue in:title "<phrase>"` and no other shape
        if method != "GET" or set(q) - {"q", "per_page", "page"}:
            die("gh: Validation Failed (HTTP 422)")
        mq = re.fullmatch(r'repo:([^ ]+/[^ ]+) is:issue in:title "([^"]+)"', q.get("q", ""))
        # todo-md's S24 open-bug search and backlog-flow S1's bounded 30-day expired search
        # (the OR group in parentheses: unparenthesised, GitHub reads `(repo:… a) OR b`, which leaves the repo)
        mo = None if mq else re.fullmatch(
            r"repo:([^ ]+/[^ ]+) is:issue is:open label:bug in:title \(([a-z0-9]+(?: OR [a-z0-9]+){0,4})\)",
            q.get("q", ""),
        )
        me = None if (mq or mo) else re.fullmatch(
            r"repo:([^ ]+/[^ ]+) is:issue is:closed label:bug label:expired "
            r"closed:>=(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) in:title \(([a-z0-9]+(?: OR [a-z0-9]+){0,4})\)",
            q.get("q", ""),
        )
        m1 = mq or mo or me
        if not m1 or m1.group(1) not in st.get("repos", {}):
            die("gh: Validation Failed (HTTP 422)")
        if count_down(st, "fail_search") or ((mo or me) and count_down(st, "fail_or_search")):
            with open(st_path, "w") as f:
                json.dump(st, f)
            die("gh: Server Error (HTTP 502)")
        lag = set(st.get("search_lag") or [])     # numbers the index has not caught up with yet
        rows = [x for _, x in sorted(st["repos"][m1.group(1)].get("issues", {}).items(), key=lambda kv: -int(kv[0]))
                if x["number"] not in lag]
        if mo:
            ors = mo.group(2).split(" OR ")
            score = lambda x: sum(w in re.findall(r"[a-z0-9]+", x["title"].lower()) for w in ors)
            hits = sorted((x for x in rows if x["state"] == "open"
                           and "bug" in x.get("labels", []) and score(x)),
                          key=lambda x: -score(x))   # best match first, as GitHub's default sort; newest within a tie
        elif me:
            since_closed = me.group(2)
            ors = me.group(3).split(" OR ")
            score = lambda x: sum(w in re.findall(r"[a-z0-9]+", x["title"].lower()) for w in ors)
            hits = sorted((x for x in rows if x["state"] == "closed"
                           and "bug" in x.get("labels", []) and "expired" in x.get("labels", [])
                           and (x.get("closed_at") or x.get("updated_at") or "") >= since_closed and score(x)),
                          key=lambda x: -score(x))
        else:
            words = re.findall(r"[a-z0-9]+", mq.group(2).lower())
            hits = [x for x in rows if " ".join(words) in " ".join(re.findall(r"[a-z0-9]+", x["title"].lower()))]
        per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
        print(json.dumps({"total_count": len(hits), "incomplete_results": False,
                          # each hit's repository, as GitHub's search gives it; `search_foreign` (a slug) names
                          # another, as a query GitHub parsed past its `repo:` would
                          "items": [dict(x, comments=len(x["comments"]), repository_url="https://api.github.com/repos/"
                                         + (st.get("search_foreign") or m1.group(1)))
                                    for x in hits[(page - 1) * per:page * per]]}))
        return
    m = re.fullmatch(r"/repos/([^/]+/[^/]+)(/issues(?:/(\d+)(/comments|/labels(?:/([^/]+))?)?|/comments/(\d+))?)?", u.path)
    if not m or m.group(1) not in st.get("repos", {}):
        die("gh: Not Found (HTTP 404)")
    repo = st["repos"][m.group(1)]
    issues = repo.setdefault("issues", {})
    out = None
    if m.group(2) is None:                          # the repository object
        if method != "GET" or q:
            die("gh: Not Found (HTTP 404)")
        out = {k: v for k, v in repo.items() if k != "issues"}
        out["full_name"] = m.group(1)
    elif m.group(6):                                # /issues/comments/<id>: a comment, by its own id
        cid = int(m.group(6))
        hit = next((c for it in issues.values() for c in it["comments"] if c["id"] == cid), None)
        if hit is None or (method == "PATCH" and count_down(st, "patch_404")):
            if hit is not None:
                with open(st_path, "w") as f:
                    json.dump(st, f)
            die("gh: Not Found (HTTP 404)")
        if method == "PATCH" and st.get("deny_comment_edit"):
            die("HTTP 403")
        if method != "PATCH" or set(body) != {"body"} or not isinstance(body["body"], str) or not body["body"]:
            die("gh: Not Found (HTTP 404)" if method == "POST" else "gh: Validation Failed (HTTP 422)")
        hit["body"] = body["body"]
        out = hit
    elif m.group(3) is None:                        # /issues
        if method == "GET":
            if set(q) - LIST_KEYS or q.get("state", "open") not in ("open", "closed", "all"):
                die("gh: Validation Failed (HTTP 422)")
            if q.get("sort", "created") not in ("created", "updated", "comments") or q.get("direction", "desc") not in ("asc", "desc"):
                die("gh: Validation Failed (HTTP 422)")
            if "since" in q and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", q["since"]):
                die("gh: Validation Failed (HTTP 422)")
            per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
            if not 1 <= per <= 100 or page < 1:
                die("gh: Validation Failed (HTTP 422)")
            if not count_down(st, "fail_list_skip") and count_down(st, "fail_list"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("gh: Server Error (HTTP 502)")
            rows = [x for _, x in sorted(issues.items(), key=lambda kv: -int(kv[0]))
                    if q.get("state", "open") in ("all", x["state"])
                    and (not q.get("labels") or all(l in x.get("labels", []) for l in q["labels"].split(",")))
                    and (not q.get("since") or x["updated_at"] >= q["since"])]
            if q.get("direction") == "asc":
                rows.reverse()
            print(json.dumps([dict(x, comments=len(x["comments"])) for x in rows[(page - 1) * per:page * per]]))
            with open(st_path, "w") as f:
                json.dump(st, f)
            return
        if method != "POST" or set(body) - CREATE_KEYS or not isinstance(body.get("title"), str) or not body["title"]:
            die("gh: Validation Failed (HTTP 422)")
        if len(body["title"]) > 256:
            die("gh: Validation Failed (HTTP 422)")
        if count_down(st, "fail_create"):
            with open(st_path, "w") as f:
                json.dump(st, f)
            die("gh: Server Error (HTTP 502)")
        n = str(max([int(k) for k in issues] or [0]) + 1)
        issues[n] = {"number": int(n), "title": body["title"], "body": body.get("body") or "", "state": "open",
                     "labels": list(body.get("labels") or []), "created_at": now, "updated_at": now, "comments": []}
        out = dict(issues[n], comments=0)
        if count_down(st, "lose_create"):
            with open(st_path, "w") as f:
                json.dump(st, f)
            die("error connecting to api.github.com")
    else:                                           # /issues/<n>[/comments|/labels[/<name>]]
        num = m.group(3)
        if num not in issues:
            die("gh: Not Found (HTTP 404)")
        it = issues[num]
        sub = m.group(4) or ""
        if sub == "/comments" and method == "GET":
            if set(q) - {"per_page", "page", "since"}:
                die("gh: Validation Failed (HTTP 422)")
            per, page = int(q.get("per_page", 30)), int(q.get("page", 1))
            print(json.dumps(it["comments"][(page - 1) * per:page * per]))
            return
        if sub == "/comments":
            if method != "POST" or set(body) != {"body"} or not isinstance(body["body"], str) or not body["body"]:
                die("gh: Validation Failed (HTTP 422)")
            if count_down(st, "fail_comment"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("gh: Server Error (HTTP 502)")
            ids = [c["id"] for i in issues.values() for c in i["comments"]]
            it["comments"].append({"id": max(ids or [100]) + 1, "body": body["body"], "created_at": now})
            it["updated_at"] = now
            out = it["comments"][-1]
            if count_down(st, "lose_comment"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("error connecting to api.github.com")
        elif sub == "/labels":
            if method != "POST" or set(body) != {"labels"} or not isinstance(body.get("labels"), list) \
                    or not all(isinstance(x, str) and x for x in body["labels"]):
                die("gh: Validation Failed (HTTP 422)")
            if count_down(st, "fail_labels"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("gh: Server Error (HTTP 502)")
            cur = list(it.get("labels") or [])
            for lbl in body["labels"]:
                if lbl not in cur:
                    cur.append(lbl)
            it["labels"] = cur
            it["updated_at"] = now
            out = [{"name": x} for x in cur]
        elif sub.startswith("/labels/"):
            lbl = unquote(m.group(5) or "")
            if method != "DELETE" or q:
                die("gh: Not Found (HTTP 404)")
            if count_down(st, "fail_labels"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("gh: Server Error (HTTP 502)")
            cur = list(it.get("labels") or [])
            if lbl not in cur:
                die("gh: Not Found (HTTP 404)")
            cur.remove(lbl)
            it["labels"] = cur
            it["updated_at"] = now
            out = [{"name": x} for x in cur]
        elif not sub and method == "PATCH":
            if q or not body or set(body) - PATCH_ISSUE_KEYS:
                die("gh: Validation Failed (HTTP 422)")
            if "state" in body and body["state"] not in ("open", "closed"):
                die("gh: Validation Failed (HTTP 422)")
            if "labels" in body and (not isinstance(body["labels"], list)
                                     or not all(isinstance(x, str) and x for x in body["labels"])):
                die("gh: Validation Failed (HTTP 422)")
            if st.get("deny_patch_issue"):   # a token that may comment but not reopen: refused for good
                die("gh: Resource not accessible by integration (HTTP 403)")
            if count_down(st, "fail_patch_issue"):
                with open(st_path, "w") as f:
                    json.dump(st, f)
                die("gh: Server Error (HTTP 502)")
            if "state" in body:
                it["state"] = body["state"]
                it["closed_at"] = now if body["state"] == "closed" else None
            if "state_reason" in body:
                it["state_reason"] = body["state_reason"]
            if "labels" in body:
                it["labels"] = list(dict.fromkeys(body["labels"]))
            if "title" in body and isinstance(body["title"], str):
                it["title"] = body["title"]
            if "body" in body and isinstance(body["body"], str):
                it["body"] = body["body"]
            it["updated_at"] = now
            out = dict(it, comments=len(it["comments"]))
        elif not sub and method == "GET":
            out = dict(it, comments=len(it["comments"]))
        else:
            die("gh: Not Found (HTTP 404)")
    with open(st_path, "w") as f:
        json.dump(st, f)
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1:])
