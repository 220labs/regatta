#!/usr/bin/env python3
"""A confidential scope's Course pages, in its spacesheep Team (docs/sheep-teams-2026-11-03.md S4, under D2-A:
the owner's key and account, a Team per scope; D1-B for the scope that asked: pages, sessions apart).

keel's `never_mirrored` fences every confidential scope's repo by name (hooks/sheep_gate.py's `private_part`),
and it stays as it is: the thread judges, the note passes and the lookout's tiers keep asking it, so a published
scope's words still never reach a model provider. Two readers alone ask here first, keel's deploy (`sheep`) and
`keel line`'s plan, and the fence lifts for them only when the owner set a Team on the scope by hand
(`scopes set <scope> --sheep-publish pages|all --sheep-team <team>`) and the core's `scope_sheep(path)` grants it
for the file being published (docs/sheep-scope-rule-2026-11-07.md: git's checkout, the registry's keys, one
confidential taker). `status` names a scope's session default and grants no page; no block, an invalid one, a
torn registry, a guarded repo, `transcripts` and the layer's `rules/` stay fenced.

The page goes out with `--team`, and is trusted only on the server's answer (option C of the design's keel table):
a new page must say where it lives (`lives_in`), in this team (its id or slug), with no auto-join domain and
nothing public; an update must not report another team (`team_unchanged`). A new page that misses is deleted at
once by the caller. The CLI must be 1.35.0 or newer (the first with `--team`; an older one takes the flag without a
word and publishes personal), checked before any deploy: a deploy-then-delete on an old CLI is never the road.

    scope_publish(common, gate, path, repo, rel, layer)  the scope's block for this doc, or None (fenced)
    cli_floor_problem(version_text)                       why the CLI cannot deploy to a Team, or None
    team_problem(team, res, update)                       why the server's answer is no page in that Team, or None

Nothing here names a host, a login or a person. Stdlib, Python 3.9.
"""
import re
from pathlib import Path

CLI_FLOOR = (1, 35, 0)                 # spacesheep's first CLI with --team and teamFor (the design's mechanics)
PAGE_PUBLISH = ("pages", "all")        # the sheep.publish values that grant Course pages; `status` grants none
WIDE_FLAGS = ("public", "open", "signedin", "listed")
# an e-mail domain in the audience's words: anyone at acme.example, or an address (a Team's domain rule widens
# who may open a page without changing the team's id: the design's risk list)
DOMAIN_RE = re.compile(r"@|\b[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")


def scope_publish(common, gate, path, repo, rel, layer=""):
    """{"publish", "team"} when the doc at PATH (repo REPO, REL inside it) may go to its confidential scope's
    Team, else None. COMMON is the core's module, GATE keel's hooks/sheep_gate.py, LAYER the knowledge layer's
    repo name (its `rules/` never leaves, keel D4). Fails closed: anything that does not read is None."""
    try:
        if not path or not isinstance(repo, str) or not repo:
            return None
        if layer and repo == layer and (rel or "").startswith("rules/"):
            return None
        if getattr(gate, "PRIVATE_UNREAD", True):
            return None                     # the guarded list does not read: never_mirrored's own fence stands
        # never_mirrored's guarded names (the overlay's list and transcripts), by any path part, case-folded:
        # scope_sheep fences a guarded key or folder too; this keeps the name rule the fence itself reads
        guarded = {n.casefold() for n in (getattr(gate, "PRIVATE_REPOS", None) or ())}
        # and the registry's own `guarded` names, which private_part also reads (policy[2]): a guarded checkout
        # outside the projects folder, named by a key whose parts lack the name, got a Team page (the landing
        # review, round 1). A policy that does not read is never_mirrored's fail-closed state: fenced here too
        policy = gate._confidential_policy()
        if policy is None or gate.confidential_roots() is None:
            return None
        guarded |= {n.casefold() for n in (policy[2] or ()) if isinstance(n, str)}
        if any(part.casefold() in guarded for part in Path(repo).parts):
            return None
        if any(part.casefold() in guarded for part in Path(str(path)).resolve().parts):
            return None
        # and REL's own parts: the blob road (the lookout's redeploy, a plumbed pull's) hands the checkout as PATH, so a
        # guarded folder inside the repo fenced the checkout road alone (the S4 fix round's review, round 3)
        if any(part.casefold() in guarded for part in Path(rel or "").parts):
            return None
        block = common.scope_sheep(str(path))
        if not isinstance(block, dict) or block.get("publish") not in PAGE_PUBLISH:
            return None
        team = block.get("team")
        if not isinstance(team, str) or not team.strip():
            return None
        return {"publish": block["publish"], "team": team.strip()}
    except Exception:   # cq: broad-except a core or a gate of another shape, an unreadable folder: fenced, as before S4
        return None


def cli_version(text):
    """(major, minor, patch) from `spacesheep --version`'s output, else None."""
    m = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def cli_floor_problem(text):
    """Why the CLI whose `--version` printed TEXT cannot publish into a Team, or None."""
    v = cli_version(text)
    if v is None:
        return "the spacesheep CLI's version does not read (%r) — a Team page needs %s or newer" % (
            (text or "").strip()[:40], ".".join(map(str, CLI_FLOOR)))
    if v < CLI_FLOOR:
        return ("the spacesheep CLI is %s, older than %s, which publishes into a Team — an older CLI takes --team "
                "without a word and publishes the page personal (npm i -g spacesheep@latest)"
                % (".".join(map(str, v)), ".".join(map(str, CLI_FLOOR))))
    return None


def team_of(res):
    t = res.get("team")
    if not isinstance(t, dict) and isinstance(res.get("space"), dict):
        t = res["space"].get("team")
    return t if isinstance(t, dict) else None


def team_names(t):
    """The ways a server's team object names its team for the registry: id and slug, never the title."""
    return {str(t.get(k)) for k in ("id", "slug") if t and t.get(k)}


def team_problem(team, res, update, pin_team_id=None):
    """Why deploy's JSON RES is not a page in TEAM (the registry's id or slug) with that Team's audience, or
    None. UPDATE: the deploy wrote over the pinned page (the server keeps a page's team on an update, so only a
    report of another team counts); otherwise the page is new and must say where it lives. PIN_TEAM_ID: the id the
    pinned page's first deploy read for TEAM; an update answer naming the team by that id alone is the same team
    (the landing review: an id-only answer read as a miss, and an update miss deletes the page)."""
    if not isinstance(res, dict):
        return "the deploy's answer does not read"
    t = team_of(res)
    if update:
        if res.get("team_unchanged"):
            return "the pinned page lives outside team %s (the server kept its own audience)" % team
        if t and team not in team_names(t) and not (pin_team_id and str(t.get("id") or "") == str(pin_team_id)):
            return "the pinned page lives in team %s, not %s" % (t.get("slug") or t.get("id"), team)
    else:
        if "lives_in" not in res or res.get("team_missed"):
            return "the server did not say the page lives in team %s (no lives_in: an older server drops --team)" % team
        if not t:
            return "the server's answer names no team for the page (lives in: %s)" % res.get("lives_in")
        if team not in team_names(t):
            return "the page went to team %s, not %s" % (t.get("slug") or t.get("id"), team)
    access = res.get("access") if isinstance(res.get("access"), dict) else {}
    wide = [k for k in WIDE_FLAGS if res.get(k) or access.get(k)]
    if wide or (res.get("visibility") not in (None, "private")):
        return "the page is open beyond the team (%s)" % (", ".join(wide) or res.get("visibility"))
    lives = res.get("lives_in")
    if isinstance(lives, str):
        # past the team's own title, which may itself hold ": " (the S4 build review, round 2)
        name = str((t or {}).get("name") or "")
        if name and lives.startswith(name + ": "):
            said = lives[len(name) + 2:]
        else:
            said = lives.split(": ", 1)[1] if ": " in lives else lives
        if DOMAIN_RE.search(said):
            return "the team's audience reaches a domain (lives in: %s)" % lives
    return None
