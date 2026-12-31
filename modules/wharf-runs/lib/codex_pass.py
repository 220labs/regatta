"""What a Codex start asks Codex itself about its hooks, and the judge of a `harness run --mode pass`'s one wall:
vendor-hooks' guards entry in the login's hooks.json, run by Codex (its own listing) for the checkout the pass starts
in. The codex adapter (bin/harness_adapters/codex.py) calls both; they live here so the adapter stays under the code
gate's giant size (the landing review's fix round, 2026-12-22). Python 3.9, stdlib only.
"""
import json
import os
import subprocess
import threading


def pass_guards_why(home, cwd, inventory):
    """Load the installed writer and judge the pass's sole wall; absence refuses the start."""
    import common
    tool = common.tool("vendor-hooks")
    if not tool:
        return "vendor-hooks is not installed here: a Codex pass has no guards to run (lighthouse's vendor-hooks apply)"
    try:
        vh = common.load_source("pass_vendor_hooks", str(tool))
    except (OSError, ValueError, ImportError, SyntaxError) as e:
        return "vendor-hooks does not load (%s): a Codex pass has no guards (pull main)" % type(e).__name__
    return guards_why(vh, os.path.join(home, "hooks.json"), cwd, inventory)


def hook_inventory(argv, cwd, env, timeout=15):
    """Ask Codex (ARGV: its `app-server` with hooks on) to discover all active sources for CWD, including inline,
    project and plugin hooks. No thread or turn starts, so no hook runs. Keep stdin open until the reply: EOF can end
    app-server before its asynchronous hooks/list request finishes. Never persist hook trust. ValueError when Codex
    does not answer in TIMEOUT seconds or answers with an error."""
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()

    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    try:
        send({"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "regatta_hook_check", "version": "1"}}})
        for line in proc.stdout:
            reply = json.loads(line)
            if reply.get("id") not in (1, 2):
                continue   # app-server notifications are not the inventory
            if "error" in reply or "result" not in reply:
                raise ValueError("Codex could not list the active hooks")
            if reply["id"] == 1:
                send({"method": "initialized"})
                send({"id": 2, "method": "hooks/list", "params": {"cwds": [cwd]}})
            else:
                return reply["result"]
        raise ValueError("Codex ended before listing the active hooks (or the query timed out)")
    finally:
        timer.cancel()
        proc.kill()
        proc.communicate()


def guards_why(vh, path, cwd=None, inventory=None):
    """None when PATH (a Codex home's hooks.json) holds vendor-hooks' one guards entry, as `vendor-hooks check` judges
    it (exactly its handler among the PreToolUse hooks), VH (vendor-hooks, loaded) has a current adapter, and, with CWD,
    Codex's own listing for it (INVENTORY(cwd)) runs that guard: one active, enabled guard and no warning or error;
    else why not. A pass has no other wall, so a file that does not read, a missing or stale entry, a guard turned
    off in config.toml's hooks.state or a listing that does not read refuses the start. Other hooks the owner keeps
    there are the owner's."""
    try:
        if not vh.adapter_ok():
            return "vendor-hooks' guard adapter is absent or outdated: a Codex pass would run no guard (pull main)"
        with open(path) as f:
            cfg = json.load(f)
        groups = (cfg.get("hooks") or {}).get("PreToolUse") or [] if isinstance(cfg, dict) and isinstance(cfg.get("hooks"), dict) else []
        hs = [(g, h) for g in groups if isinstance(g, dict) for h in g.get("hooks") or [] if isinstance(h, dict)]
        mine = [h for _, h in hs if vh.ours(h.get("command"))]
        if mine != [vh.handler("codex")]:
            return ("%s holds %s: a Codex pass runs only behind vendor-hooks' one guards entry (vendor-hooks apply)"
                    % (path, "no regatta guards entry" if not mine else "a stale or doubled regatta entry"))
        # a group whose matcher narrows it guards only those tools, so `"matcher": "Bash"` would pass while apply_patch
        # ran unguarded: only every tool's ("", as vendor-hooks' plan_codex writes it) counts, as agy's _guards_why
        # judges its own (the landing review, 2026-12-18)
        if any(vh.ours(h.get("command")) and g.get("matcher", "") not in ("", "*", ".*") for g, h in hs):
            return ("%s's regatta guards entry sits under the matcher %r: a Codex pass runs only behind guards on "
                    "every tool (vendor-hooks apply)" % (path, next(g.get("matcher") for g, h in hs if vh.ours(h.get("command")))))
        if cwd and inventory:
            # the file is what Codex is told, its listing what it runs: a guard someone turned off in config.toml's
            # hooks.state passes the file and runs nowhere, as the build road's _build_hook_flags refuses it
            # (the landing review's fix round, 2026-12-22)
            try:
                inv = inventory(cwd)
            except (OSError, ValueError) as e:
                return ("Codex could not list its active hooks for %s (%s): a Codex pass starts only behind guards "
                        "Codex runs" % (cwd, e))
            rows = (inv.get("data") or []) if isinstance(inv, dict) else []
            want = vh.handler("codex")["command"]
            on = [h for r in rows if isinstance(r, dict) for h in r.get("hooks") or []
                  if isinstance(h, dict) and h.get("eventName") == "preToolUse" and h.get("command") == want]
            if not rows or any(not isinstance(r, dict) or r.get("warnings") or r.get("errors") for r in rows):
                return "Codex's hook listing for %s holds a warning or an error: a Codex pass has no sure guards" % cwd
            if len(on) != 1 or on[0].get("enabled") is not True:
                return ("Codex lists %s: a Codex pass runs only behind vendor-hooks' guards Codex runs (turn the "
                        "guard on in config.toml's hooks.state, or vendor-hooks apply)"
                        % ("the regatta guard disabled" if len(on) == 1 else "%d regatta guards" % len(on)))
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return "%s does not read as Codex's hooks (%s): a Codex pass has no guards (vendor-hooks apply)" % (path, type(e).__name__)
    return None
