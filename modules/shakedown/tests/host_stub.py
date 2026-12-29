"""A cloud of files for test_hosts.py: gcloud, yard-node and ssh, by the name each is called under.

$HOST_STUB/world.json holds the project's instances, what each guest was sent, and a case's knobs. Every face refuses a
call that does not come under the environment's own config dir, reach and gcloud folder.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402 — the suite's ownership helper

# The case's own folder holds this world, its HOME and both config dirs; run by itself, a live one is refused.
own_config.own(Path(os.environ["HOST_STUB"]).parent if "HOST_STUB" in os.environ else Path(sys.argv[1]), "test_hosts.py")
ROOT = Path(os.environ["HOST_STUB"])
ORG = "qz-env"
STATE = Path(os.environ["HOST_STUB_STATE"]) / "env"
LOGINS = [ORG + "-login-1", ORG + "-login-2"]
ZONES = ["us-central1-a", "europe-west1-b"]


def fail(code, said):
    sys.stderr.write(said + "\n")
    return code


def gcloud(w, a):
    assert os.environ["CLOUDSDK_CONFIG"] == str(STATE / "gcloud") and "GOOGLE_APPLICATION_CREDENTIALS" not in os.environ
    assert "CLOUDSDK_CORE_ACCOUNT" not in os.environ and "--quiet" in a and os.environ["CLOUDSDK_PYTHON"] == "/a/python"
    assert (STATE / "gcloud").stat().st_mode & 0o777 == 0o700   # the real one keeps the key there
    if a[:2] == ["auth", "activate-service-account"]:
        path = Path(a[2].split("=", 1)[1])
        assert path.stat().st_mode & 0o777 == 0o600 and STATE in path.parents
        assert json.loads(path.read_text())["type"] == "service_account"
        w["key_path"] = str(path)
        return 0   # it prints nothing on stdout
    assert a[:2] == ["compute", a[1]] and a[1] in ("instances", "disks", "zones") and a[2] == "list" and a[3].startswith("--project=qz-env-"), a
    if "key_path" not in w or w.get("cloud_silent") in (True, a[3].split("=")[1]):
        return fail(1, "ERROR: (gcloud.compute.%s.list) no answer" % a[1])
    if a[1] == "zones":
        print(json.dumps([dict(name=z, status="UP") for z in ZONES]))
        return 0
    if a[1] == "disks":
        print(json.dumps([dict(name=n, zone="https://www.googleapis.com/compute/v1/projects/%s/zones/%s" % (p, z))
                          for p, z, n in w.get("disks", []) if p == a[3].split("=")[1]]))
        return 0
    zone = "https://www.googleapis.com/compute/v1/projects/qz/zones/%s"
    print(json.dumps([dict(name=n, status=s, zone=zone % w.get("zones", {}).get(n, ZONES[0])) for n, s in w["instances"].items()
                      if w["where"].get(n, "qz-env-project") == a[3].split("=")[1]] +
                     [dict(name=n, status=s, zone=zone % z) for n, z, s in w.get("by_hand", [])]))   # listed last
    return 0


def yard_node(w, a):
    verb, name = a[0], a[a.index("--node") + 1]
    cfg = Path(os.environ["REGATTA_CONFIG"])
    folder, reach = cfg / "wharf-runs/nodes" / name, Path(os.environ["YARD_NODE_SSH_CONFIG"])
    assert cfg == STATE / "config" and reach == STATE / "reach" / name / "ssh_config"
    assert os.environ["CLOUDSDK_CONFIG"] == str(STATE / "gcloud")
    assert os.environ["CLAUDE_REPOS_JSON"] == str(cfg / "wharf/repos.json") and "ACCOUNTS_FILE" not in os.environ
    keys = {p.name: p.read_text().split() for p in folder.iterdir()} if folder.is_dir() else {}
    if verb == "add":
        assert a[3:] == ["--role", "shakedown"] and "role" not in keys and len(keys["logins"]) == 1
        for key, text in dict(role="shakedown", ephemeral="yes", clones="regatta ./origin/regatta.git", overlay="shakedown-overlay",
                              volumes="signins").items():
            (folder / key).write_text(text + "\n")
        return 0
    assert keys["ephemeral"] == ["yes"] and keys["provider"] == ["gcp"], keys
    if keys["gcp-zone"][0] not in ZONES:   # the adapter's first listing in a zone that is none, a drop's as a launch's
        return fail(2, "yard-node: gcloud instances list: exit 1")
    ledger = json.loads((STATE / "ledger.json").read_text())
    if verb == "launch":
        assert ledger["hosts"][name]["state"] == "making"   # written before the provider is asked
        assert all(keys[k] == [v] for k, v in ledger["hosts"][name]["cloud"].items())   # launched as the ledger says
        assert keys["logins"] == LOGINS and keys["clones"] == [] and keys["overlay"] == ["overlay"]
        assert keys["carry"] == ["regatta", "overlay", "vault", "skiff"] and keys["gcp-controller"] == ["198.51.100.9/32"]
        assert keys["user"] == ["regatta"] and keys["ssh-keys"][0] == "ssh-ed25519" and keys["gcp-machine"] == ["e2-standard-4"] and Path(keys["gcp-identity"][0]).is_file()
        if name in w["instances"]:
            return fail(5, "yard-node: %s exists: launch makes a new guest only" % name)
        disk = [keys["gcp-project"][0], keys["gcp-zone"][0], name + "-signins"]   # as signin_disk: one zone, kept by every drop
        disks = w.setdefault("disks", [])
        away = [z for p, z, n in disks if (p, n) == (disk[0], disk[2]) and z != disk[1]]
        if away:
            return fail(2, "yard-node: gcp: sign-in disk %s stands in %s, not gcp-zone %s" % (disk[2], away[0], disk[1]))
        if disk not in disks:
            disks.append(disk)
        if w.get("quota") == name:   # and the provider falls silent behind it
            w["cloud_silent"] = True
            return fail(2, "yard-node: gcp: launch failed (gcloud instances create: exit 1 (Quota 'CPUS' exceeded))")
        if w.get("no_ssh_yet") == name:   # the launch undoes itself, and keeps the disk
            return fail(2, "yard-node: gcp: launch failed (ssh %s did not answer within 300 s (Connection timed out)); its "
                           "guest/network removed, sign-in disk kept" % name)
        w.setdefault("zones", {})[name] = disk[1]
        w["instances"][name], w["guests"][name], w["where"][name] = "RUNNING", {}, keys["gcp-project"][0]
        if w.get("cut_launch") == name:
            w["cut_launch"] = None
            return fail(6, "yard-node: gcp: cut; cleanup held; retry drop --node " + name)
        reach.write_text("Host %s\n" % name)
        (reach.parent / (name + ".known_hosts")).write_text("" if w.get("unpinned") else "192.0.2.42 ssh-ed25519 AAAAC3fixture\n")
        return 0
    if verb == "drop":
        if w.get("no_drops") in (True, name):
            return fail(2, "yard-node: gcp: %s ownership/launch mark differs; nothing removed" % name)
        if w.get("drops_nothing"):
            return 0
        w["instances"].pop(name, None)
        w["guests"].pop(name, None)
        return 0
    assert verb == "up", a
    guest = w["guests"][name]
    assert guest["GH_TOKEN"] and guest["reloaded"] and sorted(guest["logins"]) == LOGINS   # `up` clones and signs in nothing
    if w.get("up_fails") and w.get("up_fails_on", name) == name:
        print("verdict\nFAIL   " + w["up_fails"])
        return 1
    guest["up"] = True
    print("ok     regatta check: exit 0")
    return 0


def ssh(w, a):
    name, command = a[-2], a[-1]
    known = next(x for x in a if x.startswith("UserKnownHostsFile=")).split("=", 1)[1]
    assert a[:2] == ["-F", str(STATE / "reach" / name / "ssh_config")] and "ssh-ed25519" in Path(known).read_text()
    if name not in w["guests"] or w.get("ssh_silent") == name:
        return fail(255, "ssh: connect to host %s port 22: Connection timed out" % name)
    guest = w["guests"][name]
    if command == "systemctl --user daemon-reload":
        guest["reloaded"] = True
    elif "invalid skiff token" in command:   # shakedown_node.PUT_TOKEN
        guest["GH_TOKEN"] = hashlib.sha256(json.load(sys.stdin).encode()).hexdigest()
    elif "node_walk_home" in command:   # account-tokens' REMOTE_AGENT
        ask = json.load(sys.stdin)
        logins = guest.setdefault("logins", {})
        assert ask["kind"] == "node" and ask["home"] == "~/.claude-" + ask["label"] and ("token_b64" in ask) == (ask["mode"] == "deliver")
        if ask["mode"] == "check" and logins.get(ask["label"]) != ask["sha256"]:
            print(json.dumps(dict(ok=False, status="owed")))
            return 1
        logins[ask["label"]] = ask["sha256"]
        print(json.dumps(dict(ok=True, status="ok")))
    elif "yard-tidy.timer" in command:   # shakedown_hosts.READ
        first = json.loads((STATE / "ledger.json").read_text())["spec"]["node"]
        print(json.dumps({**dict(host=name + "-agent", dispatch=first, check=0, queue="https://github.com/%s/logbook.git" % ORG,
                                 credentials={"GH_TOKEN": guest["GH_TOKEN"]}, vault=False, tidy="active",
                                 repositories=[ORG + "/skiff", ORG + "/logbook"], unread={},
                                 builders=dict(codex=[1, "FAIL   no sign-in"], antigravity=[0, "ok"])), **w.get("read", {})}))
    elif "settings.json" in command:
        print(json.dumps([json.dumps(w["settings"])]))
    elif " regatta regatta check" in command:
        return w.get("check", 0)
    elif "dispatch --queue --all --json" in command:
        print(json.dumps(dict(entries=[])))
    elif command.endswith(" --cancel") or command.endswith(" --queue-only"):
        move(command.split()[-4], "put" if command.endswith("only") else "removed")
    else:
        assert " dispatch host o" in command or "queue-repos" in command or "skiff: queue probe" in command, command
        w["lane"] = command.split(" dispatch ")[-1] if " dispatch " in command else w.get("lane")
    return 0


def move(branch, word):
    """One move of BRANCH on the queue's ref, in the organization's logbook."""
    work, bare = ROOT / "queue", Path(os.environ["FORGE_STUB"]) / "git" / ORG / "logbook.git"
    run = lambda *g: subprocess.run(["git", *g], check=True, capture_output=True, timeout=60)
    if not work.is_dir():
        run("init", "-q", str(work))
        (work / "log/x").mkdir(parents=True)
    log = work / "log/x/day.jsonl"
    old = log.read_text() if log.exists() else ""
    log.write_text(old + json.dumps(dict(branch=branch, move=word, at=1 + old.count("\n"))) + "\n")
    run("-C", str(work), "add", "-A")
    run("-C", str(work), "commit", "-q", "-m", word)
    run("--git-dir=" + str(bare), "fetch", "-q", str(work), "+HEAD:refs/regatta/queue")


if __name__ == "__main__":
    path = ROOT / "world.json"
    world, face, argv = json.loads(path.read_text()), sys.argv[1], sys.argv[2:]
    world["calls"].append(" ".join([face, *argv]) if face != "ssh" else "ssh " + argv[-2])
    try:
        code = dict(gcloud=gcloud, yard_node=yard_node, ssh=ssh)[face](world, argv)
    finally:
        path.write_text(json.dumps(world))
    sys.exit(code)
