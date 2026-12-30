"""The roster of Aurora's weekly council (council-pass-redo S2): which models read one scope blind, and the login and
settings each may use as an arm and as the pen. It reads config, asks the peers' own checks, and starts and writes
nothing. No run reads a roster yet (S10 plans one, S12 runs one).

`pass_keys` is weekly-run's one reader of the `aurora/scope-pass-*` keys, shared so the two never read a key apart; it
refuses a list. `request` reads them for a council, which only a comma in a vendor's model value asks for: 2 or 3 models
of the configured harness (`a, b`), or a mixed list, every entry tagged (`agy=a,codex=b`). A tag is the owner's yes to
that vendor, as an arm and as the pen. `plan` authorizes the roster or refuses it whole: any entry may end up the pen
(the first that answers, in this order). What changes by the hour (a spent week, a sign-in, the run cap) is asked at
each start instead, and costs that arm alone: here such a login is None, with the reason.
"""
import os
import re

WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+/-]*$")
ROOM = re.compile(r"% ≥ |limits unknown")   # account pick's words for a login short of room, never for a route
ROUTE = " (tenants)"   # how account ends the words for a login its tenants keep off a repo
PROVIDER = {"agy": "antigravity", "codex": "codex"}


class Refused(Exception):
    """Why no council may run, in one line."""


def read_key(read, k):
    """(name, value or None, why): one key's words, joined since bootstrap writes one a line. READ: the core's
    config_read."""
    name = "aurora/scope-pass-" + k
    lines, why = read(name)
    if why:
        return name, None, "%s cannot be read (%s)" % (name, why)
    return name, None if lines is None else " ".join(" ".join(lines).split()), None


def one_word(read, k):
    """(value or None, why): a model id, an effort and a login label hold no spaces."""
    name, text, why = read_key(read, k)
    if text is not None and not WORD.match(text):
        return None, "%s holds %r, not one word" % (name, text)
    return text, why


def harness_of(read):
    h, why = one_word(read, "harness")
    if why is None and h is not None and h not in ("claude", "agy", "codex"):
        why = "aurora/scope-pass-harness names %r, not claude, agy or codex" % h
    return h or "claude", why


def pass_keys(read):
    """weekly-run's single pass: ["ok", harness, model, effort, account] (a vendor's; "" for an absent key), or
    ["refuse", why]. Claude's pass never reads the vendor keys."""
    h, why = harness_of(read)
    vals = [h]
    for k in ("model", "effort", "account"):
        if why is None and h != "claude":
            v, why = one_word(read, k)
            vals.append(v or "")
    return ["refuse", why] if why else ["ok"] + vals


def parse(harness, text):
    """[(harness, model)] in the order written, from a model value holding a comma."""
    def no(why):
        raise Refused("aurora/scope-pass-model holds %r: %s" % (text, why))
    parts = [p.strip() for p in text.split(",")]
    if not 2 <= len(parts) <= 3:
        no("a council is 2 or 3 models")
    tagged = ["=" in p for p in parts]
    if any(tagged) and not all(tagged):
        no("tag every entry (agy=MODEL,codex=MODEL) or none")
    out = []
    for p in parts:
        h, model = p.split("=", 1) if "=" in p else (harness, p)
        if h not in PROVIDER:
            no("%r is no vendor of this council (agy, codex)" % h)
        if not WORD.match(model):
            no("%r is no model id" % model)
        out.append((h, model))
    if out[0][0] != harness:
        no("its first entry is not on aurora/scope-pass-harness (%s)" % harness)
    if [h for h, _ in out].count("codex") > 1:
        no("one Codex model at most: harness allows one Codex turn per council")
    return out


def request(read):
    """{"harness", "entries", "effort", "account"} when the config asks for a council, else None (main's single pass)."""
    h, why = harness_of(read)
    text = None
    if why is None and h != "claude":
        _, text, why = read_key(read, "model")
    if why:
        raise Refused(why)
    if text is None or "," not in text:
        return None
    out = {"harness": h, "entries": parse(h, text)}
    for k in ("effort", "account"):
        out[k], why = one_word(read, k)
        if why:
            raise Refused(why)
    return out


def arm_site(harness, model):
    """council's own arm for MODEL. Its runners send the model of the row they are handed, so a worker gets a copy with
    its own; council never asks whether that vendor serves it. Anthropic's models on agy have a row of their own."""
    family = model.split("-", 1)[0]
    if harness == "codex" and family not in ("gemini", "claude"):
        return "codex"
    if harness == "agy" and family in ("gemini", "claude") and not model.endswith("-max"):
        return "antigravity" if family == "gemini" else "antigravity-claude"
    raise Refused("model %s has no council arm on %s" % (model, harness))


def sent(adapter, harness, model, effort):
    """(model, effort) as HARNESS's adapter sends them: agy's level is in its model id, Codex's effort has a ceiling."""
    if harness == "codex":
        return model, adapter.effort_capped(effort)
    model = adapter.model_for(model, effort)
    level = adapter.LEVELLED.search(model)
    return model, level.group(1) if level else effort


def plan(common, req, anchor, confidential, sources=(), nested=""):
    """REQ authorized for the scope at ANCHOR, or Refused. CONFIDENTIAL: scope-pass where's word. SOURCES: every other
    repo whose text may reach a prompt. NESTED: the WEEKLY_RUN this job inherited. Harness judges this process's own
    environment, so the caller drops the session words weekly-run's pass start drops."""
    if nested:
        raise Refused("started inside weekly-run %s: a nested run starts no vendor" % nested)
    if confidential != "no":
        raise Refused("the scope is confidential, or not known to be open: its evidence stays inside its fence")
    paths = {n: common.tool(n) for n in ("council", "harness")}
    for s in (anchor, *sources):   # None or "" would be judged as the folder this process stands in
        if not s or not os.path.isabs(s) or not os.path.isdir(s):
            raise Refused("source %r is no folder here by its full path: it cannot be judged" % (s,))
    if None in paths.values():
        raise Refused("%s is not installed here" % next(n for n in paths if paths[n] is None))
    try:
        council, harness = (common.load_source(n, str(p)) for n, p in paths.items())
        return authorize(common, council, harness, req, str(anchor), [str(s) for s in sources])
    except Refused:
        raise
    except (Exception, SystemExit) as e:   # cq: broad-except a peer's own refusal, or one that could not be asked
        raise Refused((str(e).splitlines() or [""])[0][:400] or type(e).__name__) from e


def authorize(common, council, harness, req, anchor, others):
    root = harness.repo_root(anchor)
    top = root and harness.pass_checkout(anchor, root)
    why = (harness.pass_caller_refusal(harness.unattended_mark())
           or (None if top else "%s is no primary checkout on its primary branch" % anchor)
           or harness.pass_optin_refusal(top)
           or ("%s is a public repo: no vendor's plan login runs there" % root if harness.public_repo(root) else None))
    if why:
        raise Refused(why)
    if req["effort"] and req["effort"] not in council.gate.EFFORTS:
        raise Refused("aurora/scope-pass-effort names %r, not one of %s" % (req["effort"], ", ".join(council.gate.EFFORTS)))
    tool = council.account_tool()
    if not tool:
        raise Refused("lighthouse's account is not installed here: no login can be proved")
    paths, names = judged(common, council, harness, [anchor] + others)
    commit = council.git(anchor, "rev-parse", "--verify", "HEAD^{commit}")
    adapters, entries = harness.adapters(), []
    for slot, (h, model) in enumerate(req["entries"], 1):
        row, state, why = council.arm_row(arm_site(h, model))
        if row is None:
            raise Refused("model %d (%s): %s" % (slot, model, why or state))
        if row["provider"] != PROVIDER[h] or row.get("env"):
            raise Refused("model %d (%s): %s is not its table's own row (provider %s%s)" % (
                slot, model, row["site"], row["provider"], "".join(", " + v for v in sorted(row.get("env") or ()))))
        row, rec = dict(row, model=model), {}
        # no quote is ever passed: a guarded source needs the owner's own, which no weekly run holds
        why, user = council.arm_gates(row, rec, names, {}, anchor, commit, None, paths=others)
        why = why or council.cli_missing(row["provider"])
        if why:
            raise Refused("model %d (%s): %s" % (slot, model, why))
        adapter = harness.chosen(adapters, h)[0]
        own = h == req["harness"]   # the effort and account keys are the configured harness's alone
        effort, account = (req["effort"], req["account"]) if own else (None, None)
        entries.append({
            "slot": slot, "harness": h, "row": row, "user": user, "wall": rec.get("wall"),
            "arm": settings(council, tool, paths, adapter, h, model, row.get("effort") if h == "codex" else None, None),
            "pen": settings(council, tool, paths, adapter, h, model, effort, account)})
    if not any(e["arm"]["effective"]["account"] for e in entries):
        raise Refused("no model has a login with room now: " + "; ".join(e["arm"]["why"] for e in entries))
    return {"harness": req["harness"], "anchor": anchor, "commit": commit, "sources": [anchor] + others, "entries": entries}


def judged(common, council, harness, given):
    """(every path GIVEN is judged by, their repos' names), or Refused where one may reach no vendor. S5 asks again at a start."""
    # by its main checkout too: a worktree standing elsewhere carries its own folder's name, which no list holds
    repo_of = council.jev().repo_of
    roots = {p: harness.repo_root(p) for p in given}   # asked once: a second ask could go unanswered
    for p in given:   # git's silence is not "no repo", though the core's own fence reads it so
        if not roots[p] and common.file_checkout(os.path.join(p, "x")):
            raise Refused("git does not answer in %s: it cannot be judged" % p)
    paths = list(dict.fromkeys(given + [roots[p] or p for p in given]))
    names = list(dict.fromkeys(repo_of(p) or p for p in paths))
    scopes = council.judge_scope(*names, *paths).scopes   # a scope's allowlist is for a council the owner starts
    reg, torn = common.read_registry()   # one read for every path: one torn between two would read as no scopes
    if torn:
        raise Refused("the scope registry does not read: no weekly council until it does")
    if scopes or any(common.fenced_scopes(p, reg or {}) for p in paths):
        raise Refused("a source is guarded or in a confidential scope: no weekly council reads it")
    return paths, names


def login_for(council, tool, harness, paths, prefer=None):
    """(the login HARNESS would run on for PATHS, the anchor first, or None; why it is None). A login short of room now is
    None, for one path too (account's bars are per repo). One that nobody names, that no tenant lets on the anchor, or that
    another path does not run on, is Refused, and so is a mismatch with no reason. S5 and S9 ask again at a start."""
    def pick(path, want):
        return council.fence.login_road.picked(PROVIDER[harness], path, tool, cached=True, prefer=want, notes=False)
    try:
        got = pick(paths[0], prefer)
    except ValueError as e:
        said = re.search(r"\((.*)\)$", str(e))
        if said and all(s.endswith(ROUTE) for s in said.group(1).split("; ")):   # every login's bar is the route
            raise Refused("no %s login runs on this anchor: %s" % (harness, said.group(1))) from e
        return None, str(e)
    if not got:
        raise Refused("no %s login is named for this anchor (account pick): an unproved one runs no council" % harness)
    for p in paths[1:]:
        try:
            theirs = pick(p, got["account"]) or {}
            said = "; ".join("%s: %s" % tuple(s) for s in theirs.get("skipped") or [])
        except ValueError as e:
            theirs, said = {}, str(e)
        if theirs.get("account") != got["account"]:
            why = re.search(r"(?:^|\(|; )%s: ([^;(]*)" % re.escape(got["account"]), said)
            if why and ROOM.search(why.group(1)):
                return None, "%s for %s: %s" % (got["account"], p, why.group(1).strip())
            raise Refused("%s does not run on %s, the %s login of this anchor" % (p, got["account"], harness))
    return got["account"], None


def settings(council, tool, paths, adapter, harness, model, effort, account):
    """What is asked and what would be sent, apart. ACCOUNT is a preference, as `harness run --account` takes it."""
    login, why = login_for(council, tool, harness, paths, account)
    as_sent = sent(adapter, harness, model, effort)
    return {"requested": {"model": model, "effort": effort, "account": account}, "why": why,
            "effective": {"model": as_sent[0], "effort": as_sent[1], "account": login}}


def lines(p):
    """The plan's effective settings, a line per model, for a dry run."""
    def said(s):
        e = s["effective"]
        return "%s, effort %s, login %s" % (e["model"], e["effort"] or "(its default)", e["account"] or "none now: " + s["why"])
    return ["model %d on %s: arm %s; as the pen %s" % (e["slot"], e["harness"], said(e["arm"]), said(e["pen"]))
            for e in p["entries"]]
