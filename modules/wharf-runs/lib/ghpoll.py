"""REST polling shapes for check_ci; no credentials or persistent cache."""
import json
import re
from urllib.parse import urlencode


def headers(text):
    """Response headers, also from gh's captured GH_DEBUG=api stderr."""
    return {m[1].lower(): m[2].strip() for m in re.finditer(
        r"(?im)^(?:[<>] )?([a-z][a-z0-9-]*):[ \t]*([^\r\n]*)", text)}


def rate_pause(text, now):
    try:
        status, _, _ = response(text)
    except ValueError:
        status = None
    if status == 304:
        return None   # conditional responses remain valid when the primary budget is exhausted
    h = headers(text)
    if not (re.search(r"rate limit|abuse detection|too many requests", text, re.I)
            or h.get("x-ratelimit-remaining") == "0"
            or re.search(r"HTTP/[\d.]+ 429\b", text)):
        return None
    try:
        retry = max(0.0, float(h.get("retry-after", "0")))
        if h.get("x-ratelimit-remaining") == "0" or "secondary" not in text.lower():
            reset = h.get("x-ratelimit-reset")
            if reset is not None:
                return max(retry, float(reset) - now, 0.0)
        return max(retry, 60.0)
    except ValueError:
        return 60.0


def responses(text):
    """Every included reply in order; preceding redirects have no terminal body."""
    text = text.replace("\r\n", "\n")
    while True:
        match = re.match(r"HTTP/[\d.]+ (\d{3})[^\n]*\n", text)
        if not match:
            raise ValueError("missing HTTP response")
        head, sep, body = text.partition("\n\n")
        if not sep:
            raise ValueError("missing HTTP headers")
        more = body.startswith("HTTP/")
        yield int(match[1]), headers(head), "" if more else body
        if more:
            text = body
            continue
        return


def response(text):
    """gh api --include's last response (redirects may precede it)."""
    last = None
    for last in responses(text):
        pass
    return last


def record_reply(args, text, core):
    """Observe only the REST road that already includes headers, before a refusal can raise."""
    if args[:2] != ("gh", "api") or len(args) < 3 or "--include" not in args:
        return
    try:
        common = core()
        record = getattr(common, "gh_call_record", None)
        classify = getattr(common, "gh_call_limited", None)
        if record is not None:  # an older installed core leaves observation off
            for status, h, body in responses(text):
                if classify is not None and classify(status, body):
                    record(status, args[2], h, limited=True)
                else:
                    record(status, args[2], h)
    except Exception:  # noqa: BLE001  # cq: broad-except optional reply counts never change the CI verdict
        pass


def is_read(args):
    if args[:2] == ("gh", "api"):
        # Bare API calls here are GETs. Any explicit method must say GET; fields default to POST.
        methods = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--method", "-X")]
        return all(m == "GET" for m in methods) and (bool(methods) or not any(
            a in ("-f", "-F", "--field", "--raw-field", "--input") or
            a.startswith(("--field=", "--raw-field=", "--input=", "-f", "-F")) for a in args[3:]))
    return args[:3] in (("gh", "pr", "list"), ("gh", "pr", "view"),
                       ("gh", "run", "view"), ("gh", "run", "list"))


class Polls:
    def __init__(self, read):
        self.read = read
        self.cache = {}
        self.allowances = {}   # low-budget pauses by reset time; a header-less reply cannot erase one

    def allowance(self, h):
        try:
            limit, remaining, reset = (int(h[k]) for k in (
                "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset"))
        except (KeyError, ValueError):
            return
        if limit > 0 and 0 <= remaining * 10 < limit:
            step = min(300.0, 60.0 * limit / (10 * max(1, remaining)))
            self.allowances[reset] = max(step, self.allowances.get(reset, 0.0))

    def pause(self, now, since=0.0):
        """Seconds to leave between two reads, the first one `since` seconds ago: none past the reset it waits for."""
        self.allowances = {reset: step for reset, step in self.allowances.items() if reset > now}
        return max((min(step, reset - now + since) for reset, step in self.allowances.items()), default=0.0)

    def get(self, path, timeout=None):
        previous = self.cache.get(path)
        extra = ["--header", "If-None-Match: " + previous[0]] if previous else []
        p = self.read("gh", "api", path, "--method", "GET", "--include", *extra,
                      timeout=timeout, raw=True)
        status, h, body = response(p.stdout)
        if status in (200, 304):
            self.allowance(h)
        if status == 304:
            if not previous:
                raise ValueError("304 without cached response")
            return previous[1], previous[2]
        if status != 200:
            raise ValueError("unsuccessful HTTP response")
        data = json.loads(body)
        # Each page keeps its Link with its body: a 304 commonly omits Link.
        link = h.get("link", "")
        if h.get("etag"):
            self.cache[path] = (h["etag"], data, link)
        else:
            self.cache.pop(path, None)
        return data, link

    def pages(self, path, field=None, timeout=None):
        rows = []
        for page in range(1, 11):
            data, link = self.get(path + ("&" if "?" in path else "?") +
                                  "per_page=100&page=%d" % page, timeout)
            batch = data[field] if field else data
            if not isinstance(batch, list) or not all(isinstance(r, dict) for r in batch):
                raise ValueError("unreadable page")
            rows.extend(batch)
            if not re.search(r'rel="next"', link):
                return rows
        raise ValueError("pagination bound exceeded")


def bucket(state):
    return {"success": "pass", "failure": "fail", "error": "fail", "timed_out": "fail",
            "action_required": "fail", "cancelled": "cancel",
            "neutral": "skipping", "skipped": "skipping", "stale": "pending"}.get(state, "pending")


def checks(polls, slug, sha, timeout=None):
    root = "repos/%s/commits/%s/" % (slug, sha)
    runs = polls.pages(root + "check-runs?filter=latest", "check_runs", timeout)
    statuses = polls.pages(root + "status", "statuses", timeout)
    rows = []
    for r in runs:
        if not isinstance(r.get("name"), str) or not r["name"] or r.get("status") not in (
                "queued", "in_progress", "completed", "waiting", "requested", "pending"):
            raise ValueError("unreadable check run")
        rows.append(dict(name=r["name"], bucket=bucket(r.get("conclusion")) if r["status"] == "completed"
                         else "pending", link=r.get("details_url") or r.get("html_url") or ""))
    # The combined status endpoint returns the newest status for each context.
    for s in statuses:
        if not isinstance(s.get("context"), str) or not s["context"] or s.get("state") not in (
                "success", "failure", "error", "pending"):
            raise ValueError("unreadable commit status")
        rows.append(dict(name=s["context"], bucket=bucket(s["state"]), link=s.get("target_url") or ""))
    return rows


def pull_fields(p, slug):
    """Keep check_ci's internal PR shape and its same-repository fence."""
    head, base = p["head"], p["base"]
    return dict(number=p["number"], isDraft=p.get("draft", False), headRefOid=head["sha"],
                body=p.get("body") or "", baseRefName=base["ref"], labels=p.get("labels") or [],
                isCrossRepository=(head.get("repo") or {}).get("full_name", "").lower() != slug.lower())


def pulls(polls, slug, branch, state):
    query = urlencode(dict(head=slug.split("/")[0] + ":" + branch, state="open" if state == "open" else "closed",
                           base="main"))
    rows = polls.pages("repos/%s/pulls?%s" % (slug, query))
    return [pull_fields(p, slug) for p in rows if state != "merged" or p.get("merged_at")]
