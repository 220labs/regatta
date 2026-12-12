#!/usr/bin/env python3
"""Fence MCP servers by login and confidential scope (stdlib, Python 3.9).

Rows: <config>/lighthouse/connectors.json; absent means closed=["slack"], no rows.
Passes are silent; refusals are PreToolUse deny JSON, with no tool arguments read or stored.
--explain SERVER [--cwd DIR] [--login LABEL] [--transcript PATH] prints the same verdict as JSON,
exiting 0 for pass, 3 for refusal. The hook itself exits 0 after emitting its decision.
Each hook invocation owns its imports, scope snapshot and budget; no other hook is needed.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import signal
import time

from design_route import CoreMissing, core
import secrets_guard as fence


CONFIG = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
ROWS = CONFIG / "lighthouse" / "connectors.json"
DEFAULT_CLOSED = ["slack"]
BUDGET = 20  # leave time to emit a refusal before hooks.json's 30-second timeout


class BudgetExpired(BaseException):
    """Escape the path readers' fail-open OSError/Exception handlers on expiry."""


@contextmanager
def budget():
    def expired(signum, frame):
        raise BudgetExpired()

    previous = signal.signal(signal.SIGALRM, expired)
    started = time.monotonic()
    timer = signal.setitimer(signal.ITIMER_REAL, BUDGET)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if timer[0]:
            signal.setitimer(signal.ITIMER_REAL, max(0.000001, timer[0] - (time.monotonic() - started)), timer[1])


def word(value):
    return isinstance(value, str) and bool(value.strip()) and not any(ord(c) < 32 for c in value)


def unique_pairs(pairs):
    doc = {}
    for key, value in pairs:
        if key in doc:
            raise ValueError("duplicate rows key")
        doc[key] = value
    return doc


def dangling(path):
    """PATH or any folder above it is a link whose target is gone: unreadable, never absent."""
    return any(p.is_symlink() and not p.exists() for p in (path, *path.parents))


def rows():
    """Only ENOENT for the file itself is absence: a dangling link, the file's or a parent's, is unreadable."""
    try:
        doc = json.loads(ROWS.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
    except FileNotFoundError:
        if dangling(ROWS):
            raise ValueError("dangling rows link") from None
        return {"closed": DEFAULT_CLOSED, "servers": {}}
    if not isinstance(doc, dict) or set(doc) != {"closed", "servers"}:
        raise ValueError("expected closed and servers")
    if not isinstance(doc["closed"], list) or not all(word(s) for s in doc["closed"]):
        raise ValueError("closed must hold name fragments")
    if not isinstance(doc["servers"], dict):
        raise ValueError("servers must be an object")
    for label, servers in doc["servers"].items():
        if not word(label) or not isinstance(servers, dict):
            raise ValueError("login rows must be objects")
        for server, scope in servers.items():
            if not word(server) or "__" in server or not word(scope):
                raise ValueError("server rows must name a scope or open")
            if server.casefold().startswith("claude_ai_") and scope == "open":
                raise ValueError("claude.ai connectors require a confidential scope")
    return doc


class IdentityUnreadable(Exception):
    """An identity registry failed to read, distinct from a session with no label."""


def identity_json(path, absent, required=False):
    """REQUIRED: absence itself is unreadable. Decided from the failed read, never a prior
    exists(): a re-link (`ln -sfn` unlinks first) between the two would read as absent."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        if not required and not dangling(path):
            return absent
        raise IdentityUnreadable(path) from error
    except (OSError, ValueError, RecursionError) as error:
        raise IdentityUnreadable(path) from error


def login(named=()):
    """Account's label, None after a successful unlabeled read, or IdentityUnreadable.

    Use the core's account readers, including Orca's read-back. With no core, the
    same explicit/Orca homes can still identify an open row; scope rows refuse later.
    Read both files once: the core's default readers intentionally discard Orca errors.
    NAMED, the logins whose own row names the server: an unmatched session where one of
    them has no home here (an Orca login not read back) cannot be told from that login.
    """
    home = Path.home()
    here = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude").expanduser()
    accounts_file = Path(os.environ.get("ACCOUNTS_FILE") or CONFIG / "lighthouse" / "accounts.json")
    orca_file = Path(os.environ.get("ACCOUNT_ORCA_FILE") or home / ".claude" / "account-orca.json")
    try:
        # the overlay is installed but this key is not written: refuse, as design_route does,
        # rather than read "no registry" as an unlabeled session that a `*` row may open
        required = not os.environ.get("ACCOUNTS_FILE") and (CONFIG / "regatta" / "overlay").exists()
    except OSError as error:
        raise IdentityUnreadable(accounts_file) from error
    data = identity_json(accounts_file, {"accounts": []}, required=required)
    accounts = data.get("accounts", []) if isinstance(data, dict) else None
    if not isinstance(accounts, list) or not all(isinstance(a, dict) for a in accounts):
        raise IdentityUnreadable(accounts_file)
    orca = identity_json(orca_file, {})
    if not isinstance(orca, dict) or any(not isinstance(v, dict) for k, v in orca.items() if not k.startswith("_")):
        raise IdentityUnreadable(orca_file)
    try:
        try:
            common = core()
        except CoreMissing:
            common = None
        if common:
            candidates = common.account_rows(accounts, home, orca=orca)

            def account_home(a):
                return common.account_home(a, home, orca=orca)
        else:
            candidates = [a for a in accounts if isinstance(a, dict)]
            listed = {a.get("label") for a in candidates}
            extra = [dict(label=k, via="orca", provider=v.get("provider")
                          if isinstance(v.get("provider"), str) else "claude")
                     for k, v in orca.items() if not k.startswith("_") and k not in listed and isinstance(v, dict)]
            at = next((n for n, a in enumerate(candidates) if a.get("primary")), len(candidates))
            candidates[at:at] = extra

            def account_home(a):
                source = orca.get(a.get("label"), {}) if a.get("via") == "orca" else a
                value = source.get("home") if isinstance(source, dict) else None
                if not word(value):
                    return None
                return (home / value[2:] if value.startswith("~/") else Path(value)).absolute()

        for row in candidates:
            path = account_home(row)
            if row.get("provider", "claude") == "claude" and path and \
                    os.path.realpath(path) == os.path.realpath(here) and word(row.get("label")):
                return row["label"]
        # An unmatched session may be a named login with no home here: a `via: orca` row or an
        # implicit Orca login orca-sync never read back on this Mac. Only unmatched sessions pay.
        # a recorded home that is gone on this Mac (a stale Orca read-back) is no home here either
        homed = set()
        for row in candidates:
            path = account_home(row)
            if path is not None and os.path.isdir(path):
                homed.add(row.get("label"))
        gone = sorted(str(label) for label in named if label not in homed)
        if gone:
            raise IdentityUnreadable(f"{orca_file} (no home here for {', '.join(f'`{g}`' for g in gone)}: "
                                     "run `account orca-sync`, or give the login its accounts.json row)")
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise IdentityUnreadable(f"{accounts_file} and {orca_file}") from error
    return None


def verdict(number, allow, reason):
    return {"verdict": number, "decision": "pass" if allow else "refuse", "reason": reason}


def scoped(scope, cwd, transcript):
    """Apply secrets_guard's start judgement to this scope, on one checked snapshot.

    Its inner list is a union: judging only the named scope prevents an overlapping
    scope from granting it. Bind the imported module's readers for this call only;
    core paths also handle absolute scope members absent from the repo-key table.
    The original fence's gone-worktree, scratch and transcript rules still apply.
    """
    try:
        common = core()
        if common.registry_unreadable():
            return verdict(6, False, "the scope registry does not read; repair wharf/repos.json")
        reg, unreadable = common.read_registry()
        if unreadable:
            return verdict(6, False, "the scope registry does not read; repair wharf/repos.json")
        entry = ((reg or {}).get("scopes") or {}).get(scope)
        if not isinstance(entry, dict) or entry.get("confidential") is not True:
            return verdict(6, False, f"scope `{scope}` is unknown or not confidential; repair the server row")
        snapshot = {**reg, "scopes": {scope: entry}}
        paths = [str(p) for p in common.scope_paths(scope, reg=snapshot, worktrees=fence._trees)]
        previous = fence._registry, fence.scope_paths
        try:
            fence._registry = lambda: (snapshot.get("repos") or {}, snapshot["scopes"])
            fence.scope_paths = lambda name: paths
            fence.fences(cwd, transcript=transcript)
            # The path fence skips a scope with no dirs, even if scratch paths remain.
            inside = bool(paths) and bool(fence.fences.inner)
        finally:
            fence._registry, fence.scope_paths = previous
    except CoreMissing:
        return verdict(6, False, "regatta core missing or broken; install the core before using a scope row")
    except Exception:  # cq: broad-except unexpected fence failures must refuse the scoped call
        return verdict(6, False, "the scope could not be judged; repair the registry and core")
    if inside:
        return verdict(4, True, f"this session is inside `{scope}`")
    return verdict(5, False, f"this server is `{scope}`'s on this login; start the session in one of its repos")


def _judge(tool, cwd, label=None, transcript=None):
    if isinstance(tool, str) and not tool.startswith("mcp__"):
        return verdict(1, True, "not an MCP tool")
    try:
        doc = rows()
    except (OSError, ValueError, TypeError, RecursionError):
        return verdict(2, False, f"{ROWS} does not read; repair its closed list and server rows")
    parts = tool.split("__", 2) if isinstance(tool, str) else []
    if len(parts) != 3 or not word(parts[1]) or not word(parts[2]):
        return verdict(7, False, "the MCP tool name has no server key or tool; repair the server definition")
    server = parts[1]
    # The label decides only where a login's own row names this server: any other
    # verdict reads `*`, the closed list or nothing, so an identity tear leaves it alone.
    owners = {name for name, servers in doc["servers"].items() if name != "*" and server in servers}
    named = bool(owners)
    if label is None and named:
        try:
            label = login(owners)
        except IdentityUnreadable as error:
            return verdict(6, False, f"the login identity does not read; repair {error}")
    scope = doc["servers"].get(label, {}).get(server, doc["servers"].get("*", {}).get(server))
    if scope == "open":
        return verdict(3, True, "this server's row is open")
    if scope is not None:
        return scoped(scope, cwd, transcript)
    if any(fragment.casefold() in server.casefold() for fragment in doc["closed"]):
        value = "<confidential-scope>" if server.casefold().startswith("claude_ai_") else "<confidential-scope-or-open>"
        line = json.dumps({server: value}, ensure_ascii=False)
        if label is None and not named:
            try:  # the repair line names the login where it reads; a refusal either way
                label = login()
            except IdentityUnreadable:
                label = None
        return verdict(7, False, f"this server has no row on this login; add {line} under servers -> "
                       f"{json.dumps(label or '*')} in {ROWS}, after the owner identifies its sign-in's scope")
    return verdict(8, True, "no row and no closed name fragment")


def judge(tool, cwd, label=None, transcript=None):
    try:
        with budget():
            return _judge(tool, cwd, label, transcript)
    except BudgetExpired:
        return verdict(6, False, f"the connector check exceeded its {BUDGET}-second budget; check local Git and retry")


def deny(result):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                      "permissionDecisionReason": f"connector_guard: verdict {result['verdict']}: {result['reason']}"}},
                     ensure_ascii=False))


def main():
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--explain", required=True, metavar="SERVER")
        parser.add_argument("--cwd", help="default: the current directory, read inside the judge's own refusal")
        parser.add_argument("--login")
        parser.add_argument("--transcript", help="the hook's transcript_path, to preserve session-start proof after cd")
        parser.add_argument("--project-dir", help="the folder the session started in, as the hook's "
                            "CLAUDE_PROJECT_DIR; default: --cwd, never the caller's own")
        args = parser.parse_args()
        # judge the session named here, not the caller's: Bash carries no CLAUDE_PROJECT_DIR, and an
        # inherited one would judge the caller's start folder beside --cwd
        start = args.project_dir or args.cwd
        if not start:
            try:
                start = os.getcwd()
            except OSError:  # a deleted cwd: the judge below refuses it
                start = None
        if start:
            os.environ["CLAUDE_PROJECT_DIR"] = start
        else:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        if not word(args.explain) or "__" in args.explain:
            # a tool name here would be split at its first `__` and judge another server
            print(json.dumps(verdict(7, False, "SERVER is a server key, not a tool name"), ensure_ascii=False))
            return 3
        try:
            result = judge("mcp__" + args.explain + "__explain", args.cwd or os.getcwd(), args.login,
                           transcript=args.transcript)
        except Exception:  # cq: broad-except explain keeps its pass-or-refuse contract on any failure
            result = verdict(7, False, "the server could not be judged; repair the rows and configuration")
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["decision"] == "pass" else 3
    try:
        data = json.load(sys.stdin)
        result = judge(data.get("tool_name"), data.get("cwd") or os.getcwd(),
                       transcript=data.get("transcript_path"))
    except Exception:  # cq: broad-except unexpected hook failures must emit an explicit denial
        result = verdict(7, False, "the MCP call could not be judged; repair the hook input and configuration")
    if result["decision"] == "refuse":
        deny(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
