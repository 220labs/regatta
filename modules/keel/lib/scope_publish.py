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
a new page must say where it lives (`lives_in`), in this team (its id or slug); an update must not report another
team (`team_unchanged`). A new page that misses its Team is deleted at once by the caller: it is that deploy's own.
Who may open a page beyond its Team (public, open, signed in, listed, a Team's domain rule) is no miss
(confidential-doc-watch, 2026-12-07): the owner opens a page on purpose, so an update keeps the page, writes to it
and names the audience; a new page that comes back wide is set to the Team's audience where keel can, else named.
No keel road deletes a page made before the deploy at hand, or changes the audience of any other page; helm's doc
watch (`regatta helm doc-watch`) lists every such page with its live audience. The CLI must be 1.35.0 or newer (the first with `--team`; an older one takes the flag without a
word and publishes personal), checked before any deploy: a deploy-then-delete on an old CLI is never the road.

    scope_publish(common, gate, path, repo, rel, layer)  the scope's block for this doc, or None (fenced)
    cli_floor_problem(version_text)                       why the CLI cannot deploy to a Team, or None
    team_problem(team, res, update)                       why the server's answer is no page in that Team, or None
    audience_wide(res) / audience_read(res)               who beyond the Team may open the page, and whether RES says
    watch_rows(pins, read_space)                          the doc watch's read: every Team pin's page, its live audience
    audit_pages(pins, is_private, block_of, read_space, team_id_of)  `sheep audit --pages`' judgement of this host's pins
    audit_lines(r) / read_pins(state)                     its report and exit, and keel's pins as it reads them
    cli_call / team_id_reader / cli_env / block_reader    its reads through the CLI's `call` door, and each pin's scope
    page_evidence(pin, team, Reads(call))                 where the server says a pin's page lives, by Team id
                                                          (repo-sheep-team S2); CALL is cli_call's or mcp_call(mcp)
    team_bound(pin, block) / settle_words(ev, ...)        whether the pin's page is proved in the block's Team, and what
                                                          keel's deploy says where the evidence holds it (S3)
    pages_cli(environ, home) / audit_run(...)             `sheep audit --pages` whole: the CLI it reads with, and the run
    team_refusal_code / deploy_lasting(rc, err, team)     whether a failed Team deploy is the Team's, and no retry fixes it
    refusal_standing / refusal_set(state, team, ...)      that refusal, recorded per Team for an hour

Nothing here names a host, a login or a person. Stdlib, Python 3.9.
"""
import inspect
import json
import os
import re
import shutil
import subprocess
import time
from collections import namedtuple
from pathlib import Path

CLI_FLOOR = (1, 35, 0)                 # spacesheep's first CLI with --team and teamFor (the design's mechanics)
PAGE_PUBLISH = ("pages", "all")        # the sheep.publish values that grant Course pages; `status` grants none
WIDE_FLAGS = ("public", "open", "signedin", "listed")
# an e-mail domain in the audience's words: anyone at acme.example, or an address (a Team's domain rule widens
# who may open a page without changing the team's id: the design's risk list)
DOMAIN_RE = re.compile(r"@|\b[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")


def scope_publish(common, gate, path, repo, rel, layer="", reg=None):
    """{"publish", "team"} when the doc at PATH (repo REPO, REL inside it) may go to its confidential scope's
    Team, else None; with `repo_team` True where the Team is the repo's own, a `sheep.repo_teams` entry's. COMMON is
    the core's module, GATE keel's hooks/sheep_gate.py, LAYER the knowledge layer's repo name (its `rules/` never
    leaves, keel D4). REG: a registry the caller read, else read once here. Fails closed: anything that does not read
    is None."""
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
        block = _granted(common, str(path), reg)
        if not isinstance(block, dict) or block.get("publish") not in PAGE_PUBLISH:
            return None
        team = block.get("team")
        if not isinstance(team, str) or not team.strip():
            return None
        return dict({"publish": block["publish"], "team": team.strip()}, **({"repo_team": True} if block.get("repo_team") else {}))
    except Exception:   # cq: broad-except a core or a gate of another shape, an unreadable folder: fenced, as before S4
        return None


def _granted(common, path, reg):
    """The core's page grant for PATH on one registry snapshot. A core without the document mode (before repo-sheep-team
    S1) names the scope's Team for a repo that has one of its own, so it is asked only where no scope holds a map."""
    if reg is None:
        reg, torn = common.read_registry()
        if torn or reg is None:
            return None
    if "mode" in inspect.signature(common.scope_sheep).parameters:
        return common.scope_sheep(path, reg=reg, mode="document")
    if any("repo_teams" in (sc.get("sheep") or {}) for sc in (reg.get("scopes") or {}).values()):
        return None
    return common.scope_sheep(path, reg=reg)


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
    """Why deploy's JSON RES is not a page in TEAM (the registry's id or slug), or None: where the page lives, never
    who may open it (audience_wide). UPDATE: the deploy wrote over the pinned page (the server keeps a page's team on
    an update, so only a report of another team counts); otherwise the page is new and must say where it lives.
    PIN_TEAM_ID: the id the pinned page's first deploy read for TEAM; an update answer naming the team by that id alone
    is the same team (the landing review: an id-only answer read as a miss)."""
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
    return None


AUDIENCE_KEYS = WIDE_FLAGS + ("visibility",)


def _holders(res):
    """RES and the parts of it that carry a page's audience: a deploy's answer keeps it at its top and under `access`,
    get_space's under `space` too."""
    if not isinstance(res, dict):
        return []
    out = [res]
    for k in ("access", "space"):
        if isinstance(res.get(k), dict):
            out.append(res[k])
            if isinstance(res[k].get("access"), dict):
                out.append(res[k]["access"])
    return out


def audience_read(res):
    """True when RES (a deploy's or get_space's answer) says who may open the page: a visibility or one of the
    wide flags, at any holder. An answer that names none is no proof the page is the Team's alone."""
    return any(k in h for h in _holders(res) for k in AUDIENCE_KEYS)


def audience_domain(res):
    """The `lives_in` words when the Team's audience reaches an e-mail domain (anyone at acme.example), else None:
    the Team's own rule, which no share of one page narrows."""
    if not isinstance(res, dict):
        return None
    lives = res.get("lives_in")
    if not isinstance(lives, str):
        return None
    # past the team's own title, which may itself hold ": " (the S4 build review, round 2)
    name = str((team_of(res) or {}).get("name") or "")
    if name and lives.startswith(name + ": "):
        said = lives[len(name) + 2:]
    else:
        said = lives.split(": ", 1)[1] if ": " in lives else lives
    return lives if DOMAIN_RE.search(said) else None


def audience_wide(res):
    """Who beyond its Team may open the page RES describes, as words (`public`, `open`, `signedin`, `listed`, another
    visibility, `domain (lives in: …)`), [] for the Team's own audience. `signed_in` and `signedin` are one word."""
    wide = []
    for h in _holders(res):
        for k in WIDE_FLAGS:
            if h.get(k) and k not in wide:
                wide.append(k)
        v = h.get("visibility")
        if isinstance(v, str) and v and v != "private":
            v = "signedin" if v.replace("_", "").replace("-", "") == "signedin" else v
            if v not in wide:
                wide.append(v)
    dom = audience_domain(res)
    if dom:
        wide.append("domain (lives in: %s)" % dom)
    return wide


def _routed(pins, space):
    """True when no pin on this host ever checked SPACE into a Team (`team_space`), deployed it (`space` with a `url`),
    let it go or lost it: a Routed: line's page another host made, whose Team binding that host holds (keel's
    routed_elsewhere, without its checkout test: this host's pins all count)."""
    for q in pins.values():
        if not isinstance(q, dict):
            continue
        if q.get("team_space") == space or (q.get("space") == space and q.get("url")) or q.get("old_space") == space:
            return False
        if space in (q.get("let_go") or []):
            return False
    return True


def audit_pages(pins, is_private, block_of, read_space, team_id_of=None, in_entry=None):
    """`sheep audit --pages`' judgement (read-only; docs/sheep-teams-2026-11-03.md S4's G2, carried by
    docs/sheep-pages-carry-split-2026-12-04.md S1): every page keel's pins on this host (PINS, sheep.json) hold for a
    private repo, held to where it may live. IS_PRIVATE(repo): the gate's private_part, from one read of the registry
    the caller made; IN_ENTRY(repo, top): whether a repo it lets through lies under a confidential scope's entry
    the registry's `repos` lacks. BLOCK_OF(top, repo, rel): scope_publish() on the pin's checkout TOP, asked for every judged pin,
    TOP None where the pin names none (a Routed: page's pin holds the page alone): the caller finds a checkout.
    READ_SPACE(space): ("ok", get_space's answer), ("gone", None) or ("unread", why). TEAM_ID_OF(team): the Team's id
    as list_teams gives it under the caller's key, else None.
    A hit: a stray a deploy could not delete at once, still the owner's to delete (`team_strays`: keel deletes no page
    made before the deploy at hand), an update miss waiting to be let go (`team_miss`,
    once, though it is still the pinned page), a page with no Team or never checked into its Team (`team_space`), a
    scope that names no Team now or another, and a page get_space reads in another Team or in none. A Routed: line's
    page another host checked in is judged by get_space alone. Named, never counted: a page the pin let go (not read
    back), a routed page in its Team, and a page get_space no longer finds, but only where TEAM_ID_OF gives the
    page's own Team id (the pin's, where it has one): another account's key reads every page so (claim 5). The page
    `line_first` gave up for a Routed: one (`gave_up_space`), which it leaves up, is read back and held to the scope's
    Team as well: a hit outside it, unread where it does not read, passing in it or gone. A pin whose page another pin
    checked into the same Team from the same checkout is judged by that pin's binding (keel's team_twin). A Team
    is compared by id, the pin's `team_id`, else TEAM_ID_OF's, never by a name (R7); an id that resolves neither way,
    or an answer with no team field, leaves the page unread, never a hit (claim 3).
    Returns {hits, left, unread, routed: [(key, words or space)], gone: [(key, space, routed)], read}."""
    out = {"hits": [], "left": [], "gone": [], "unread": [], "routed": [], "read": 0}
    for key, pin in sorted(pins.items()):
        if not isinstance(pin, dict) or "@" not in key:
            continue
        repo = key.split("@", 1)[0]
        try:
            if not is_private(repo) and not (in_entry and in_entry(repo, pin.get("repo_path"))):
                continue
        except Exception:   # cq: broad-except a gate that will not answer for a repo: judged, as a private one
            pass
        team = pin.get("team")
        for st in pin.get("team_strays") or []:
            if isinstance(st, dict) and st.get("space"):
                out["hits"].append((key, "page %s was put outside team %s and could not be deleted at once — the "
                                         "owner's to delete by hand"
                                    % (st.get("url") or st["space"], team or "?")))
        miss = pin.get("team_miss")
        if isinstance(miss, dict) and miss.get("space"):
            out["hits"].append((key, "page %s was reported outside team %s and waits to be let go (left up as it is)"
                                % (miss.get("url") or miss["space"], team or "?")))
        for s in pin.get("let_go") or []:
            out["left"].append((key, s))
        space, top, rel = pin.get("space"), pin.get("repo_path"), key.partition("@")[2].partition(":")[2]
        block = block_of(top, repo, rel)   # claim 1: `keel sheep` leaves a Routed: page's pin with the page alone
        gave, told = pin.get("gave_up_space"), set(pin.get("let_go") or []) | {
            x.get("space") for x in (pin.get("team_strays") or []) + [miss] if isinstance(x, dict)}
        if gave and gave not in told | {space}:   # line_first leaves this host's page up: held to the Team too
            if block is None:
                out["unread"].append((key, "the scope, or a checkout of %s, does not read here, or names no Team: "
                                           "page %s, given up for a Routed: page, is not judged" % (repo, gave)))
            else:
                bucket, item = _read_back(gave, gave, block["team"], "", False, read_space, team_id_of)
                if bucket in ("hits", "unread"):   # gone, or in its Team: the given-up page passes
                    out[bucket].append((key, "page %s, given up for a Routed: page: %s" % (gave, item[0])))
        if not space or (isinstance(miss, dict) and miss.get("space") == space):
            continue   # no page; or the miss above, still pinned until its drain: one hit, not two
        out["read"] += 1
        shown = pin.get("url") or space
        # keel's team_twin: another pin that checked this page into the same Team from the same checkout binds it
        bound = pin
        if team and pin.get("team_space") != space:
            bound = next((q for k2, q in sorted(pins.items()) if k2 != key and isinstance(q, dict)
                          and q.get("team") == team and q.get("team_space") == space
                          and q.get("checkout") == pin.get("checkout")), pin)
        team_space = bound.get("team_space")
        routed = bool(block) and team_space != space and _routed(pins, space)
        if block is None and team_space != space and _routed(pins, space):   # this host never made it
            out["unread"].append((key, "the scope, or a checkout of %s, does not read here: whether page %s is a "
                                       "Routed: page in its Team is not judged" % (repo, shown)))
            continue
        if not routed:
            if not team:
                out["hits"].append((key, "a private repo's page with no Team (%s)" % shown))
                continue
            if team_space != space:
                out["hits"].append((key, "page %s was never checked into team %s" % (shown, team)))
                continue
        if block is None:
            out["hits"].append((key, "its scope names no Team now (or no checkout of %s is on this host): page %s "
                                     "stays in team %s" % (repo, shown, team)))
            continue
        want = block["team"] if routed else team
        if block["team"] != want:
            out["hits"].append((key, "the scope's Team is %s, page %s is in %s" % (block["team"], shown, team)))
            continue
        pinned_id = "" if routed else str(bound.get("team_id") or "")
        bucket, item = _read_back(space, shown, want, pinned_id, routed, read_space, team_id_of)
        if bucket:
            out[bucket].append((key,) + item)
    return out


def _read_back(space, shown, want, pinned_id, routed, read_space, team_id_of):
    """audit_pages' read of one page in team WANT: (bucket, item) for its answer, or (None, None) where it passes."""
    listed = str((team_id_of(want) if team_id_of else None) or "")
    how, got = read_space(space)
    # gone only where list_teams under this key gives the page's own Team id: the pin's team_id alone never
    # suffices (keel's deploy writes it on every pin), and another account's key reads every page gone (claim 5)
    why = getattr(team_id_of, "why", None)
    if how == "gone" and not listed and why:
        return "unread", ("get_space finds no page %s, and list_teams did not read (%s): whether this key is on team "
                          "%s is not known" % (shown, why, want),)
    if how == "gone" and (not listed or pinned_id and listed != pinned_id):
        return "unread", ("get_space finds no page %s, and list_teams under this key gives team %s %s: a key off the "
                          "Team reads every page so" % (shown, want, "id %s, not %s" % (listed, pinned_id)
                                                        if listed else "no id"),)
    if how == "gone":
        return "gone", (space, routed)
    if how != "ok":
        return "unread", ("get_space %s: %s" % (space, got),)
    holder = got.get("space") if isinstance(got, dict) and isinstance(got.get("space"), dict) else got
    if not isinstance(holder, dict) or ("team" not in holder and not (isinstance(got, dict) and "team" in got)):
        return "unread", ("get_space %s answered with no team field" % space,)
    seen = team_of(got)
    if seen and not seen.get("id") and want not in team_names(seen):
        return "unread", ("get_space names page %s's team with no id" % shown,)
    want_id = pinned_id or listed
    same = bool(seen) and (want in team_names(seen) or bool(want_id) and str(seen.get("id") or "") == want_id)
    if not same and seen and not want_id:
        return "unread", ("get_space reads page %s in team %s, and team %s's id did not read (no team_id on the pin, "
                          "%s)" % (shown, seen.get("id") or seen.get("name"), want,
                                    "list_teams did not read: %s" % why if why else "none from list_teams"),)
    if not same:   # by id only: another Team's slug names another scope
        return "hits", ("get_space reads page %s in team %s, not %s"
                        % (shown, (seen or {}).get("id") or (seen or {}).get("name") or "none", want),)
    return ("routed", (space,)) if routed else (None, None)


def audit_lines(r):
    """audit_pages' answer R as `sheep audit --pages` prints it, and its exit: 1 on a hit or an unread page."""
    out = ["left: %s — page %s was let go as not its Team's (not read back: it is left up, the owner's to keep or delete)" % x
           for x in r["left"]]
    out += ["routed: %s — page %s is another host's Team page; get_space reads it in its Team" % x for x in r["routed"]]
    out += ["gone: %s (%s) — get_space finds no such page; %s" % (k, s, "the host that made it deploys a new one, this "
            "host none" if routed else "keel's next deploy makes a new one") for k, s, routed in r["gone"]]
    out += ["PAGE out of its Team: %s — %s" % x for x in r["hits"]]
    out += ["UNREAD: %s — %s" % x for x in r["unread"]]
    out.append("pages: %d private repo pin(s) read, %d out of place, %d gone, %d unread" % (
        r["read"], len(r["hits"]), len(r["gone"]), len(r["unread"])) + (
        " — `spacesheep delete <uuid>` is the owner's; keel never deletes outside its own deploy" if r["hits"] else ""))
    return out, 1 if r["hits"] or r["unread"] else 0


def watch_rows(pins, read_space, team_id_of=None):
    """helm's doc watch, read-only (confidential-doc-watch): one row per page a Team pin on this host holds (a pin with
    a `team` and a `space`; twins on one page are one row), its live audience as get_space gives it. READ_SPACE(space):
    ("ok", answer), ("gone", None) or ("unread", why). A row: {space, url, keys, repo, doc, team, state: ok|gone|unread,
    audience: [audience_wide's words], why}. A page reads gone only where TEAM_ID_OF(team), list_teams under the
    caller's key, gives the pin's Team (its pinned id where the pin has one), as _read_back judges: another account's key
    reads every page not_found (claim 5), and a gone row costs the watch's silences. Calls nothing that writes: no
    deploy, share or delete."""
    rows = {}
    for key, pin in sorted((pins or {}).items()):
        if not isinstance(pin, dict) or "@" not in key or not pin.get("team") or not pin.get("space"):
            continue
        space = str(pin["space"])
        if space in rows:
            rows[space]["keys"].append(key)
            continue
        repo, _, rest = key.partition("@")
        rows[space] = {"space": space, "url": str(pin.get("url") or ""), "keys": [key], "repo": repo,
                       "doc": rest.partition(":")[2], "team": str(pin["team"]), "state": "unread", "audience": [],
                       "why": "", "_team_id": str(pin.get("team_id") or "")}
    for space, row in rows.items():
        pinned_id = row.pop("_team_id")
        try:
            how, got = read_space(space)
        except Exception as e:   # cq: broad-except one page that does not read is that row's, never the watch's
            how, got = "unread", "%s: %s" % (type(e).__name__, e)
        if how == "ok" and audience_read(got):
            row.update(state="ok", audience=audience_wide(got))
        elif how == "ok":
            row["why"] = "get_space names no audience for the page"
        elif how == "gone":
            try:
                listed = str((team_id_of(row["team"]) if team_id_of else None) or "")
            except Exception as e:   # cq: broad-except a list_teams that fails leaves the row unread, never gone
                listed, row["why"] = "", "get_space finds no page, and list_teams did not read (%s)" % str(e)[:120]
            if listed and not (pinned_id and listed != pinned_id):
                row["state"] = "gone"
            elif not row["why"]:
                row["why"] = ("get_space finds no page, and list_teams under this key gives team %s %s: a key off the "
                              "Team reads every page so" % (row["team"], "id %s, not %s" % (listed, pinned_id)
                                                            if listed else "no id"))
        else:
            row["why"] = str(got)[:160]
    return [rows[s] for s in sorted(rows)]


# A Team deploy no retry fixes: the CLI not signed in (its exit 3), or the server refusing the Team itself. The CLI (1.46.0's
# deploy.js, mcp.js) prints a refusal four ways, after `✗ `: `deploy refused — <code>: <message>`, `<code>: <message>`, the
# message alone, and an older one's JSON. The server's table has no code of the Team's own: `not_found` covers a space and a
# team alike, so the message must name a team too, and a pinned page's is asked of get_space (keel's sheep). Without the
# record each Stop hook redeployed, failed and asked for the link again.
REFUSED_RE = re.compile(r"\s*(?:[^\n:]*refused\s+—\s+)?([A-Za-z][\w.-]*):\s*(.*)", re.S)
TEAM_CODES = ("not_found", "forbidden", "invalid")
TRANSIENT_RE = re.compile(r"\b(?:retr(?:y|ies|ying)|again|later|wait\w*|busy|unavailable|temporar\w*|throttl\w*|rates?|limit(?:s|ed)?|"
                          r"quotas?|cap(?:acity)?|storage|exceed\w*|at most|(?:over)?size[ds]?|\w*bytes?|characters?|"
                          r"too (?:big|large|long|many)|max(?:imum)?|budget|allowance|slow|today|too (?:fast|often|frequent\w*|quick\w*)|(?:dai|hour|week|month)ly|"
                          r"(?:(?:per|an?|each|every|this) |/ ?)(?:day|hour|minute|second|week|month)|(?:is|are) full|space left|timed out|internal|\d+ of \d+|\d* ?[kmgt]i?b|\d+ ?(?:m?s|sec\w*|min\w*|h|hours?|days?|pages?|files?|deploys?|publish(?:es)?))\b", re.I)
REFUSALS, REFUSAL_TTL = "team-refusals.json", 3600


def _refusal(stderr, team):
    """(code, message, whether it names TEAM as a whole word) of the refusal in the CLI's STDERR, less the CLI's own `What
    to do:`; the code "" where the message stands alone."""
    said = (stderr or "").partition("✗")[2].partition("What to do:")[0]
    v, m = refusal_of(said), REFUSED_RE.match(said)
    code = str(v.get("code") or v.get("error")) if v else m.group(1) if m else ""
    said = "%s %s%s" % (v.get("message"), v.get("violations") or "", " retry" if v.get("retry_after") else "") if v else m.group(2) if m else said
    return code, said, bool(re.search(_word(team), said))


def _word(team):
    return r"(?<![\w-])%s(?![\w-])" % re.escape(team)


def team_refusal_code(stderr, team):
    """The code of the refusal in the CLI's STDERR when it reads as TEAM's: a code that names a team, or one of TEAM_CODES
    whose message names one; `denied` for a message alone that denies the Team; else ""."""
    code, said, own = _refusal(stderr, team)
    if not code:
        return "denied" if re.search(r"\bteams?\b[^.:]* not found|(?:\bno|\bunknown|(?:\bnot|\bno longer|n't) (?:on|in|a member of))"
                                     r"(?: (?:the|that|this|such|any))? (?:teams?\b|%s)"
                                     % _word(team), said, re.I) else ""
    named = own or re.search(r"\bteams?\b", said, re.I)
    return code if "team" in code.lower() or code.lower() in TEAM_CODES and named else ""


def deploy_lasting(rc, stderr, team, up=False):
    """True when a failed deploy into TEAM (exit RC, the CLI's STDERR) is one no retry fixes: not signed in, or the Team's
    refusal, unless it names a retry, a rate, a quota or a size (the Team's own name left out). UP: it refused the update of
    a page that stands, so it must name TEAM itself and not speak of the page (the generic `not_found` names a version too)."""
    if rc == 3:
        return True
    code, (_, said, own) = team_refusal_code(stderr, team), _refusal(stderr, team)
    if not rc or not code or up and not (own and not re.search(r"\b(?:this|the) (?:page|space)\b", said, re.I) or "team" in code.lower()):
        return False
    return not TRANSIENT_RE.search(re.sub(r"[_.-]", " ", code + " " + re.sub(_word(team), " ", said)))


def refusals_read(state):
    try:
        v = json.loads((Path(state) / REFUSALS).read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return v if isinstance(v, dict) else {}


def refusal_standing(state, team, now):
    """The words for TEAM's recorded refusal while it stands (REFUSAL_TTL), else None; short, as a hook's row is cut at 120
    characters."""
    e = refusals_read(state).get(team)
    if not isinstance(e, dict) or not isinstance(e.get("at"), (int, float)) or not 0 <= now - e["at"] < REFUSAL_TTL:
        return None
    return "team %s refused, retry by hand only (%d min ago): %s" % (
        team, (now - e["at"]) // 60, re.sub(r"^✗ (?:deploy refused — )?", "", str(e.get("why")))[:200])


def refusal_set(state, team, why, at):
    """Record WHY as TEAM's refusal, of a deploy begun AT, or clear it (None: a deploy checked into the Team AT), the time kept
    so a slower deploy begun before it never brings the refusal back. One lock over the read and the write; a file that does
    not write leaves no record, never a failed deploy."""
    import fcntl
    try:
        with open(Path(state) / (REFUSALS + ".lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            d = refusals_read(state)
            ok = d[team].get("ok") if isinstance(d.get(team), dict) else None
            if why is not None and isinstance(ok, (int, float)) and at < ok <= time.time():
                return
            d[team] = {"ok": at} if why is None else {"why": why, "at": at}
            tmp = Path(state) / ("%s.%d.tmp" % (REFUSALS, os.getpid()))
            tmp.write_text(json.dumps(d, sort_keys=True))
            tmp.replace(Path(state) / REFUSALS)
    except OSError:
        pass


def read_pins(state):
    """keel's page pins on this host ({key: pin}), its sheep.json in STATE as keel reads it; ValueError when it will not
    read."""
    try:
        v = json.loads((Path(state) / "sheep.json").read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError("keel's pins do not read (%s: %s)" % (Path(state) / "sheep.json", e))
    if not isinstance(v, dict):
        raise ValueError("keel's pins are no map (%s)" % (Path(state) / "sheep.json"))
    return v


def _printed(text):
    """The refusal or the MCP envelope the CLI printed in TEXT: the JSON object at its start, else the one right after its
    `✗`, where it has a `code`, an `error` or an `isError`; None for any other text."""
    for body in (text.lstrip(), text.partition("✗")[2].lstrip()):   # the start first: a `✗` may stand in its own words
        try:
            v = json.JSONDecoder().raw_decode(body)[0] if body.startswith("{") else {}
        except (ValueError, RecursionError):   # RecursionError: JSON nested past the interpreter's limit
            continue
        if v.get("code") or v.get("error") or "isError" in v:
            return v
    return None


def refusal_of(text):
    """The tool's refusal in the CLI's error output TEXT, else None: the CLI prints `✗ ` and the tool's JSON, pretty
    ({code, message, violations}, read live on 1.36.2, 2026-12-06; 1.46.0's source agrees), and an update notice may
    stand before it. Only an object at the start of the text, or else right after `✗`, counts: a refusal in
    prose that quotes a JSON fragment, or one that does not decode, is None."""
    v = _printed(text)
    return v if v and (v.get("code") or v.get("error")) else None


def _refused(v):
    """cli_call's answer for a tool's refusal V: ("gone", None) where its own code is `not_found` (its `code`, or where it
    has none its `error`; never a word of its message), else ("unread", why)."""
    if next((c for c in (v.get("code"), v.get("error")) if isinstance(c, str) and c), None) == "not_found":
        return "gone", None
    return "unread", ": ".join(str(x) for x in (v.get("code") or v.get("error"), v.get("message")) if x)[:120]


def _body(v):
    return ("ok", v) if isinstance(v, (dict, list)) else ("unread", "an answer that is not JSON")


def _result(v):
    """cli_call's answer for V, what a tool call printed: a generic call's envelope ({content: [{type, text}], isError}) is
    unwrapped, `isError` read before its text is; any other answer is the tool's own, as it stands."""
    if not isinstance(v, dict) or "isError" not in v and not isinstance(v.get("content"), list):
        return _body(v)
    parts = v.get("content") if isinstance(v.get("content"), list) else []
    text = "\n".join(str(c.get("text")) for c in parts if isinstance(c, dict) and c.get("type") == "text")
    try:
        body = json.loads(text)
    except (ValueError, RecursionError):
        body = None
    if v.get("isError"):
        coded = isinstance(body, dict) and (body.get("code") or body.get("error"))
        return _refused(body) if coded else ("unread", text.strip()[:120] or "a tool error with no words")
    return _body(body)


def cli_call(cli, env, tool, args, timeout=20):
    """One read-only MCP tool through the CLI's door (`spacesheep call <tool> k=v …`): ("ok", answer), ("gone", None)
    where the refusal's own code is `not_found` (_refused), else ("unread", why)."""
    try:
        r = subprocess.run([cli, "call", tool] + ["%s=%s" % kv for kv in args], capture_output=True, text=True,
                           env=env, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:   # ValueError: an answer not in the locale's text
        return "unread", "the CLI did not answer (%s)" % type(e).__name__
    if r.returncode == 0:
        try:
            v, _ = json.JSONDecoder().raw_decode((r.stdout or "").strip())   # the notice goes to stderr
        except (ValueError, RecursionError):
            return "unread", "an answer that is not JSON"
        return _result(v)
    for v in filter(None, map(_printed, (r.stderr or "", r.stdout or ""))):
        if v.get("isError"):
            return _result(v)
        if v.get("code") or v.get("error"):
            return _refused(v)
    err = next((ln.strip() for ln in (r.stderr or "").splitlines() if ln.strip() and not ln.strip().startswith("↑")),
               "exit %d" % r.returncode)
    return "unread", err[:120]


def mcp_call(mcp):
    """cli_call's answers over MCP, keel's client (Mcp, LazyMcp): CALL(tool, args). Its Stop for a tool's refusal carries
    the refusal whole as `said`; any other failure, a transport's or a JSON-RPC error's, says nothing of the page."""
    def call(tool, args):
        try:
            v = mcp.call(tool, dict(args))
        except Exception as e:   # cq: broad-except Stop, or a client that failed: unread, never absence
            said = getattr(e, "said", None)
            if isinstance(said, str):
                return _result({"isError": True, "content": [{"type": "text", "text": said}]})
            return "unread", (str(e) or type(e).__name__)[:120]
        return _body(v)
    return call


def _id(v):
    """V as a server's id, "" for anything that is none (a bool, an object, blank text)."""
    return str(v).strip() if isinstance(v, (str, int)) and not isinstance(v, bool) else ""


class Reads:
    """One account's answers for one run: get_space asked once a page and list_teams once, a failure kept like an answer.
    CALL(tool, args) is cli_call's or mcp_call's under that account's key. Make one per account and run, and keep none
    longer: another account's key reads other pages and Teams."""

    def __init__(self, call):
        self.call, self.pages, self._teams = call, {}, None

    def page(self, space):
        if space not in self.pages:
            self.pages[space] = self.call("get_space", [("uuid", space)])
        return self.pages[space]

    def teams(self):
        """([(id, {its id and handles})], "", "") or (None, cause, why). A handle is `name` or `slug`, never `title`."""
        if self._teams is None:
            how, v = self.call("list_teams", [])
            rows = v.get("teams") if isinstance(v, dict) else v
            paged = [h.get("next") for h in (v, v.get("page")) if isinstance(h, dict)] if isinstance(v, dict) else []
            if how != "ok":
                self._teams = None, "server", "list_teams did not read (%s)" % (v or "not_found")
            elif not isinstance(rows, list) or not all(isinstance(t, dict) and _id(t.get("id")) for t in rows):
                self._teams = None, "answer", "list_teams gave no list of Teams with their ids"
            elif any(paged):   # a Team not on this page, or a second one on its handle, may be on the next
                self._teams = None, "answer", "list_teams gave only its first page"
            else:
                self._teams = [(_id(t["id"]), {_id(t.get(k)) for k in ("id", "name", "slug")} - {""}) for t in rows], "", ""
        return self._teams


def _lives(got, space):
    """({id, name} of the Team get_space's answer GOT puts page SPACE in, None where it says null: a personal page), "", "")
    or (None, cause, why) where GOT does not say. An absent `team` is unread, never personal, though the one live read on
    record shows personal pages without the key."""
    holders = [got, got["space"]] if isinstance(got, dict) and "space" in got else [got]
    if {_id(h[k]) for h in holders if isinstance(h, dict) for k in ("id", "uuid") if k in h} != {space}:
        return None, "other_page", "get_space's answer names another page, or none"
    if not all(isinstance(h, dict) for h in holders):
        return None, "answer", "get_space's answer does not read"
    said = [h["team"] for h in holders if "team" in h]
    if not said:
        return None, "no_field", "get_space answered with no team field"
    if not all(t is None or isinstance(t, dict) and _id(t.get("id")) for t in said):
        return None, "answer", "get_space names the page's team with no id"
    if len({t and _id(t["id"]) for t in said}) > 1:
        return None, "answer", "get_space's answer names two teams for the page"
    return next((t for t in said if t and t.get("name")), said[0]), "", ""


# page_evidence's answer. kind: `in` the requested Team, `out` of it, `gone`, or `unread`. cause, for an unread one: `no_page`
# (the pin holds none, nothing was asked), `server` (no answer, a refusal, or no JSON), `answer` (JSON of another shape), `other_page`
# (get_space answered for another page), `no_field` (it names no team), `target` (the requested Team is not one this key is
# on), `ambiguous` (two Teams answer to it), `no_id` (the pin names a Team and holds no id proved for this page), `former`
# (this key is not on the pin's Team). why: its words. want: the requested Team's id. live, live_name: the Team the page is
# in; both "" on an `out` page that is personal. was: the pin's Team by its proved id. claims: whether the pin names a Team
# at all; a `gone` without it proves only that this key, on the requested Team, finds no page, so the caller judges first
# whose page it is. answer: get_space's own about this page, for audience_wide, an unread placement included.
Evidence = namedtuple("Evidence", "kind cause why want live live_name was claims answer")


def page_evidence(pin, team, reads):
    """Where PIN's page lives, held to TEAM (the Team the registry names for its repo now, by id or handle), from one
    account's READS: the one reading deploy, audit and watch share (repo-sheep-team S2). Teams are compared by server id
    alone, so a handle renamed or given to another Team since decides nothing. `gone` needs the page's own `not_found`
    and, under the same key, the requested Team and, where the pin names one, its former Team by id: a key off a Team
    finds none of its pages. Whatever does not read, or contradicts itself, is `unread`. Judges and writes nothing."""
    space = _id(pin.get("space"))
    claims = any(pin.get(k) for k in ("team", "team_id", "team_space"))
    was = _id(pin.get("team_id")) if space and pin.get("team_space") == space else ""
    how, got = reads.page(space) if space else ("none", None)
    live, cause, why = _lives(got, space) if how == "ok" else (None, "", "")
    if how not in ("ok", "gone"):
        cause, why = ("server", "get_space did not read (%s)" % got) if space else ("no_page", "the pin holds no page")
    live_id = _id((live or {}).get("id"))

    def told(kind, cause="", why="", want=""):
        name = _id((live or {}).get("name")) or live_id
        mine = how == "ok" and cause != "other_page"
        return Evidence(kind, cause, why, want, live_id, name, was, claims, got if mine else None)
    if cause:
        return told("unread", cause, why)
    teams, cause, why = reads.teams()
    if cause:
        return told("unread", cause, why)
    ids = {i for i, names in teams if _id(team) in names}
    if len(ids) != 1:
        return told("unread", *(("ambiguous", "two Teams answer to %s" % team) if ids else
                                ("target", "this key is not on team %s" % team)))
    want = ids.pop()
    if how == "ok":
        return told("in" if live_id == want else "out", want=want)
    if claims and not was:
        return told("unread", "no_id", "get_space finds no page, and the pin holds no proved id for its Team", want)
    if was and was not in {i for i, _ in teams}:
        return told("unread", "former", "get_space finds no page, and this key is not on the Team it was in (id %s)" % was, want)
    return told("gone", want=want)


def team_bound(pin, block):
    """Whether PIN's page is proved in the Team BLOCK (scope_publish's) names, and that Team came from the same source, the
    repo's own entry or the scope: the pin's `team_entry` is the block's `repo_team` at that proof."""
    return bool(pin.get("team_id") and pin.get("team") == block["team"] and pin.get("team_space") == pin.get("space")
                and bool(pin.get("team_entry")) == bool(block.get("repo_team")))


def settle_words(ev, key, pin, team, rel, reads, retry, state):
    """What a deploy says of KEY's page, which page_evidence's answer EV leaves where it is: the move, or what did not read,
    first, as checkpoint keeps 120 characters. RETRY is the deploy's command, STATE the folder of keel's pins."""
    space, page = pin["space"], pin.get("url") or pin["space"]
    # asked only where the words name the move: a server that does not answer is not waited for twice
    ids = [i for i, names in reads.teams()[0] or () if team in names] if ev.kind == "out" or ev.cause == "no_field" else []
    move = "`spacesheep spaces update %s --team-id %s`" % (space, ids[0] if len(ids) == 1 else "<team %s's id>" % team)
    if ev.kind == "out":
        return ("%s moves %s's page %s to team %s, its repo's Team now (the server has it in %s): until its owner runs it "
                "nothing is deployed to the page and no second one is made; then %s"
                % (move, rel, page, team, "team %s" % ev.live_name if ev.live else "no Team", retry))
    out = {"no_field": "a personal page reads so: its owner moves it with %s, then %s" % (move, retry),
           "target": "check that team %s exists and this host's spacesheep key is on it, then %s" % (team, retry)}
    out["no_id"] = out["former"] = (
        "put this host's spacesheep key back on team %s, or, where its owner knows the page or that Team is deleted, take `team`, "
        "`team_id` and `team_space` off the pin `%s` in %s, then %s" % (pin.get("team") or "it was in", key, Path(state) / "sheep.json", retry))
    return "team %s: %s — %s's page %s is kept, nothing deployed; %s" % (
        team, ev.why, rel, page, out.get(ev.cause, "%s asks again" % retry))


def team_id_reader(call):
    """A TEAM -> id function over one list_teams read through CALL(tool, args) (cli_call's answer), made on first use:
    the id of a Team the account is on, named by its id or its handle (list_teams' `name`, the registry's value and
    what --team takes; `title` is its display name, read live 2026-12-06), never by its title; None when the read
    fails or no Team answers to it. Its `why` is what a failed read said, else None."""
    box = {}

    def team_id_of(team):
        if "teams" not in box:
            how, v = call("list_teams", [])
            team_id_of.why = None if how == "ok" else str(v or how)
            rows = (v.get("teams") if isinstance(v, dict) else v) if how == "ok" else None   # a bare list too
            box["teams"] = [t for t in rows if isinstance(t, dict)] if isinstance(rows, list) else []
        for t in box["teams"]:
            if str(team) in {str(t.get(k)) for k in ("id", "name", "slug") if t.get(k)} and t.get("id"):
                return str(t["id"])
        return None
    team_id_of.why = None
    return team_id_of


def cli_env(cli, environ, key):
    """The CLI's environment as keel deploys with it (keel's sheep_env): KEY() (the overlay's SPACESHEEP_KEY) where
    ENVIRON has none, the CLI's own folder first on PATH and Homebrew's last, so its node is found."""
    env = dict(environ)
    k = env.get("SPACESHEEP_KEY") or key()
    if k:
        env["SPACESHEEP_KEY"] = k.strip().strip("'\"")
    first = str(Path(cli).parent)
    have = [d for d in env.get("PATH", "").split(os.pathsep) if d and d != first]
    last = [d for d in ("/opt/homebrew/bin", "/usr/local/bin") if os.path.isdir(d) and d not in have + [first]]
    env["PATH"] = os.pathsep.join([first] + have + last)
    return env


def block_reader(common, gate, pins, layer, reg=None):
    """BLOCK_OF for audit_pages: scope_publish() on the pin's checkout TOP, else on the repo's as keel's repo_tops finds
    it (any pin's repo_path for its repo, then the registry's clone by name): the first that is a checkout git can
    read, so a moved or pruned one falls back to the clone, while a None from a checkout that reads is its verdict
    (a fence); None, fenced, where none reads (a path that cannot be read counts as none). REG: the one registry
    read every pin is judged on."""
    clones, kw = {}, {} if reg is None else {"reg": reg}
    try:
        for r in common.cloned_repos():
            clones.setdefault(Path(r).name, Path(r))
    except Exception:   # cq: broad-except no registry: the pins' own paths alone
        pass
    paths = {k.partition("@")[0]: Path(q["repo_path"]) for k, q in pins.items()
             if isinstance(q, dict) and isinstance(q.get("repo_path"), str) and q["repo_path"]}

    def folder(t):
        """T when it is a checkout git can read: a `.git` folder, or a `.git` file whose `gitdir:` target is there."""
        try:
            g = Path(t) / ".git" if t else None
            if not g or not Path(t).is_dir():
                return None
            if g.is_dir():
                return Path(t)
            line = g.read_text(errors="replace").strip() if g.is_file() else ""
            to = Path(line[len("gitdir:"):].strip()) if line.startswith("gitdir:") else None
            return Path(t) if to and (to if to.is_absolute() else Path(t) / to).is_dir() else None
        except (OSError, TypeError, ValueError):   # unreadable parent, a repo_path that is no string, a NUL
            return None

    def block_of(top, repo, rel):
        top = next(filter(None, map(folder, (top, paths.get(repo), clones.get(repo)))), None)
        return scope_publish(common, gate, top, repo, rel, layer, **kw) if top else None
    return block_of


def pages_cli(environ, home):
    """The spacesheep CLI in keel's sheep_bin's order, so the audit reads with the CLI keel deploys with:
    $MEMO_SHEEP_BIN in ENVIRON when set (empty: none), else `spacesheep` on ENVIRON's PATH, else the home folder
    HOME's .local/bin/spacesheep, else Homebrew's; None where none runs."""
    if "MEMO_SHEEP_BIN" in environ:
        c = environ["MEMO_SHEEP_BIN"]
        return c if c and os.access(c, os.X_OK) else None
    for c in (shutil.which("spacesheep", path=environ.get("PATH")), str(Path(home) / ".local/bin/spacesheep"),
              "/opt/homebrew/bin/spacesheep"):
        if c and os.access(c, os.X_OK):
            return c
    return None


def audit_run(common, gate, cli, key, state, environ):
    """`sheep audit --pages` after its policy check: keel's pins in STATE (read_pins: ValueError when they do not read, as for the registry)
    judged by audit_pages, each page read back through CLI's `call` door under cli_env(CLI, ENVIRON, KEY), each pin's
    scope asked through GATE (bin/sheep's leak gate) on COMMON's registry; returns audit_lines' (lines, exit). Here,
    not in bin/sheep, so the tool stays under the quality gate's 3000 lines."""
    layer = (common.config_lines("atlas/layer") or [""])[0]
    env = cli_env(cli, environ, key) if cli else None
    pins = read_pins(state)
    # one registry snapshot for every pin: a file torn while the pages are read would name each scope Teamless
    reg, torn = common.read_registry()
    policy = None if torn else gate._confidential_policy()   # cached: scope_publish asks it this way for each pin
    if policy is None:
        raise ValueError("the registry does not read: the pages were not judged")
    paths = {k.partition("@")[0]: q["repo_path"] for k, q in pins.items()
             if isinstance(q, dict) and isinstance(q.get("repo_path"), str) and q["repo_path"]}
    placed = {Path(k).name: common.PROJECTS / k for k in (reg or {}).get("repos") or {}}

    def in_entry(repo, top):
        at = top or paths.get(repo) or placed.get(repo)
        if at:
            return gate.entry_takes_path(policy[1], at)
        # no path known: the pin's bare folder name, in each entry's own folder (`films/pre-*` takes a pin of `pre-a`)
        return any(gate.entry_takes_path([e], Path(e).parent / repo) for e in policy[1])

    def call(tool, args):
        return cli_call(cli, env, tool, args) if cli else ("unread", "no spacesheep CLI on this host")
    return audit_lines(audit_pages(pins, lambda repo: gate.private_part(repo), block_reader(common, gate, pins, layer, reg),
                                   lambda space: call("get_space", [("uuid", space)]), team_id_reader(call), in_entry))
