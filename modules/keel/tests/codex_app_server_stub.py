#!/usr/bin/env python3
"""A stand-in for `codex app-server` (sheep_trust.sh): JSON-RPC over stdio, the three methods sheep asks.

Its own trust store ($CODEX_HOME/stub-trust.json, key -> hash) plays config.toml's hooks.state; a hook's hash is
sha256 over its event, matcher and handler, so an edited entry reads `modified` as Codex's would. It validates what
the real server validates for these calls (codex-rs app-server-protocol v2: ConfigBatchWriteParams' camelCase
keyPath and mergeStrategy, the hooks.state key path), and answers only the fields sheep reads. STUB_LOG gets one
line per method; STUB_REFUSE=write answers config/batchWrite with a server error (-32000), STUB_REFUSE=validate with
the -32600 and `data` Codex 0.166.0 gives a config it will not validate, STUB_REFUSE=list-unknown answers hooks/list
as 0.166.0 answers a method it does not know (-32600, no `data`), as does any method the stub lacks; STUB_IGNORE=write answers it ok and
writes nothing (Codex that read the edit and kept the old state); STUB_NOTE=1 writes a notification in the same
write as each answer; STUB_LIST=nohash drops each hook's currentHash, STUB_LIST=elsewhere reports another sourcePath.
"""
import hashlib
import json
import os
import re
import sys

if sys.argv[1:] != ["app-server"]:
    sys.stderr.write("stub codex: only `app-server`\n")
    sys.exit(2)
# as Codex 0.170.0 does (probed, the fourth landing's review): a CODEX_HOME it is given is canonicalized, links
# followed; with none, the home folder's .codex is kept as written, so its review keys name the link's own spelling
home = os.path.realpath(os.environ["CODEX_HOME"]) if os.environ.get("CODEX_HOME") else \
    os.path.join(os.environ["HOME"], ".codex")
store = os.path.join(home, "stub-trust.json")
hooks_file = os.path.join(home, "hooks.json")


def log(line):
    if os.environ.get("STUB_LOG"):
        with open(os.environ["STUB_LOG"], "a") as f:
            f.write(line + "\n")


def trust():
    try:
        with open(store) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def snake(ev):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", ev).lower()


def hooks():
    try:
        with open(hooks_file) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return []
    t, out = trust(), []
    for ev, groups in (cfg.get("hooks") or {}).items():
        for gi, g in enumerate(groups):
            for hi, h in enumerate(g.get("hooks") or []):
                key = "%s:%s:%d:%d" % (hooks_file, snake(ev), gi, hi)
                cur = "sha256:" + hashlib.sha256(json.dumps([ev, g.get("matcher"), h], sort_keys=True).encode()).hexdigest()
                st = "trusted" if t.get(key) == cur else ("modified" if key in t else "untrusted")
                out.append({"key": key, "eventName": ev, "handlerType": h.get("type"), "command": h.get("command"),
                            "sourcePath": hooks_file, "source": "user", "isManaged": False, "currentHash": cur,
                            "trustStatus": st})
                if os.environ.get("STUB_LIST") == "nohash":
                    del out[-1]["currentHash"]
                elif os.environ.get("STUB_LIST") == "elsewhere":
                    out[-1]["sourcePath"] = "/elsewhere/hooks.json"
    return out


def answer(i, result=None, error=None):
    # STUB_NOTE=1: an unasked notification in the same write as each answer, as real Codex sends configWarning
    note = json.dumps({"method": "configWarning", "params": {}}) + "\n" if os.environ.get("STUB_NOTE") else ""
    sys.stdout.write(note + json.dumps({"id": i, "error": error} if error else {"id": i, "result": result}) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    method, params = m.get("method"), m.get("params") or {}
    log(method)
    if method == "initialize":
        answer(m["id"], {"codexHome": home})
    elif method == "hooks/list":
        if os.environ.get("STUB_REFUSE") == "list-unknown":
            answer(m["id"], error={"code": -32600, "message": "Invalid request: unknown variant `hooks/list`"})
            continue
        if not isinstance(params.get("cwds"), list):
            answer(m["id"], error={"code": -32602, "message": "cwds"})
            continue
        answer(m["id"], {"data": [{"cwd": params["cwds"][0], "hooks": hooks(), "warnings": [], "errors": []}]})
    elif method == "config/batchWrite":
        edits = params.get("edits")
        if not (isinstance(edits, list) and len(edits) == 1 and edits[0].get("keyPath") == "hooks.state"
                and edits[0].get("mergeStrategy") == "upsert" and isinstance(edits[0].get("value"), dict)):
            answer(m["id"], error={"code": -32602, "message": "invalid batch write: %r" % params})
            continue
        if os.environ.get("STUB_REFUSE") == "write":
            answer(m["id"], error={"code": -32000, "message": "refused by the stub"})
            continue
        if os.environ.get("STUB_REFUSE") == "validate":
            answer(m["id"], error={"code": -32600, "message": "approval_policy is no longer supported",
                                   "data": {"config_write_error_code": "configValidationError"}})
            continue
        if os.environ.get("STUB_IGNORE") != "write":
            t = trust()
            for k, v in edits[0]["value"].items():
                t[k] = v["trusted_hash"]
            with open(store, "w") as f:
                json.dump(t, f)
            # config.toml's hooks.state, as Codex writes it: the tables sheep's and vendor-hooks' record readers read
            with open(os.path.join(home, "config.toml"), "w") as f:
                for k, v in sorted(t.items()):
                    f.write('[hooks.state."%s"]\nenabled = true\ntrusted_hash = "%s"\n\n' % (k, v))
        answer(m["id"], {"status": "ok"})
    else:
        answer(m["id"], error={"code": -32600, "message": "Invalid request: unknown variant `%s`" % method})
