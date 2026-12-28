"""The pools file and GARM's verbs (docs/ci-solid-2026-12-04.md S5, under the owner's D5 C): one file says what every
Linux share pool is, `ci-provider --garm apply` alone writes GARM's pools from it (R9), and `--garm drain` lowers a
pool's max, never a label (R10, R20).

The pools file is the config dir's `wharf/ci-pools.json` (the caps table's successor): `hosts` with their class
(`fixed`, `slow` or `rented`), cores, RAM and quota rows; `flavors` with each one's cpus and RAM; `providers` with
their settings, a secret always by reference (`{"secret": "<name>"}`); `pools` with host, tags, priority, max,
min-idle, flavor, image and extra specs; `controller` with GARM's address, its login and its job-age backoff. The
README's "GARM's pools" holds the schema; `tests/test_garm.py` a whole file.

GARM v0.2.2's API, read from its source (params/requests.go, params/params.go, apiserver/routers/routers.go at the
tag): a pool has no name, so a pool's `runner_prefix` is its name here, and the runners it makes are named after it;
`max_runners` 0 is refused at creation, `min_idle_runners` above `max_runners` everywhere. Its runners carry two
labels of GARM's own beside the tags (`runner-pool-id=<id>`, `runner-controller-id=<id>`), which drift reads.

Everything here is pure but the Api class (one urllib call a request) and the file writers; ci-provider reads GitHub
and judges who may write."""
from __future__ import annotations

import datetime
import fcntl
import http.client
import json
import math
import os
import re
import stat
import urllib.error
import urllib.parse
import urllib.request

import runner_add

POOLS_KEY = "wharf/ci-pools.json"
CLASSES = ("fixed", "slow", "rented")
PROVIDER_KINDS = ("incus", "gcp")
PROVIDER_SAYS = "%s provider, from the pools file"   # render()'s description of a provider; Api.kinds() reads it back
ARCHES = ("amd64", "arm64")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
SECRET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
GARM_LABEL_RE = re.compile(r"^runner-(pool|controller)-id=", re.I)
INCUS_TYPES = ("container", "virtual-machine")
BOOL_FIELDS = ("include_default_profile", "external_ip_access")
# a provider field that names a file holding a secret value is rendered as a path under the secrets folder, never the value
SECRET_FILE_FIELDS = {"incus": ("client_certificate", "client_key", "tls_server_certificate"),
                      "gcp": ("credentials_file",)}
PLAIN_FIELDS = {"incus": ("url", "project_name", "unix_socket_path", "instance_type", "include_default_profile"),
                "gcp": ("project_id", "zone", "network_id", "subnetwork_id", "external_ip_access")}
# a pool's fields GARM keeps and plan compares: file key -> GARM's key
POOL_FIELDS = (("max", "max_runners"), ("min_idle", "min_idle_runners"), ("priority", "priority"),
               ("enabled", "enabled"), ("flavor", "flavor"), ("image", "image"), ("os_type", "os_type"),
               ("os_arch", "os_arch"),
               ("extra_specs", "extra_specs"), ("tags", "tags"))


class PoolsError(Exception):
    """The pools file cannot be read as one: every problem found, one a line."""


def lowered(labels):
    return {str(x).lower() for x in labels or ()}


def _int(v, low=0):
    return isinstance(v, int) and not isinstance(v, bool) and v >= low


def _num(v, low=0):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= low


def _words(v):
    return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x.strip() == x and x for x in v)


def _secret(v):
    return isinstance(v, dict) and set(v) == {"secret"} and isinstance(v["secret"], str) \
        and bool(SECRET_NAME_RE.fullmatch(v["secret"])) and ".." not in v["secret"].split("/")


def load(path):
    """The pools file at PATH, read and validated, or PoolsError naming every problem."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        raise PoolsError("%s: no pools file (the config dir's %s)" % (path, POOLS_KEY)) from None
    except (OSError, ValueError, RecursionError) as e:
        raise PoolsError("%s: unreadable (%s)" % (path, e)) from None
    problems = validate(doc)
    if problems:
        raise PoolsError("%s:\n  %s" % (path, "\n  ".join(problems)))
    return doc


# As POOL_KEYS below: `armd: true` would read as a meter nobody armed, and leave rent on without a word.
MONEY_KEYS = {"host", "armed", "desk_armed", "yard", "state_dir", "floor_state", "floor_ssh", "ceiling_usd_month",
              "priced", "infrastructure_projects", "usd_hour"}


def validate(doc):
    """The pools file's shape: a list of problems, empty when every key reads."""
    if not isinstance(doc, dict):
        return ["not a JSON object"]
    out = []
    if not (isinstance(doc.get("repository"), str) and re.fullmatch(r"[\w.-]+/[\w.-]+", doc["repository"])):
        out.append("repository: owner/name of the one repository GARM's pools serve")
    if not _words(doc.get("share_labels")):
        out.append("share_labels: the Linux share's runs-on labels, a list of words")
    out += _validate_controller(doc.get("controller"))
    flavors = _table(doc, "flavors", "{name: {cpus, ram_gb}}", out)
    for name, f in flavors.items():
        if not (isinstance(f, dict) and _int(f.get("cpus"), 1) and _num(f.get("ram_gb")) and f["ram_gb"] > 0):
            out.append("flavors.%s: cpus (1 or more) and ram_gb (above 0)" % name)
    providers = _table(doc, "providers", "{name: {kind: incus|gcp, …}}", out)
    for name, pv in providers.items():
        out += _validate_provider(name, pv)
    hosts = _table(doc, "hosts", "{name: {class, provider, …}}", out)
    for name, h in hosts.items():
        out += _validate_host(name, h, providers)
    out += host_provider_refusals(doc)
    pools = doc.get("pools")
    if not isinstance(pools, list) or not pools:
        out.append("pools: a list of pools")
        pools = []
    seen = set()
    for i, pl in enumerate(pools):
        out += _validate_pool(i, pl, seen, hosts, flavors)
    outside = doc.get("outside_garm", [])
    if not isinstance(outside, list) or any(
            not isinstance(o, dict) or not (isinstance(o.get("prefix"), str) and o["prefix"])
            or not isinstance(o.get("pool"), str) or o["pool"] not in seen for o in outside):
        out.append("outside_garm: [{prefix, pool}], runners kept outside GARM and the pool whose tags they carry")
    if "money" in doc and not isinstance(doc["money"], dict):
        out.append("money: an object (armed, host, ceiling_usd_month, …), or no key at all")
    else:
        out += ["money.%s: not a field of money here (%s)" % (k, ", ".join(sorted(MONEY_KEYS)))
                for k in doc.get("money", {}) if k not in MONEY_KEYS and not k.startswith("_")]
        out += ["money.%s: true or false" % k for k in ("armed", "desk_armed")
                if not isinstance(doc.get("money", {}).get(k, False), bool)]
    return out


def _table(doc, key, shape, out):
    got = doc.get(key)
    if not isinstance(got, dict) or not got:
        out.append("%s: %s" % (key, shape))
        return {}
    return got


def _validate_controller(c):
    if not isinstance(c, dict):
        return ["controller: an object (url, username, password, job_age_backoff_s, balancer)"]
    out = []
    if not (isinstance(c.get("url"), str) and re.match(r"^https?://[^/\s]+", c["url"])):
        out.append("controller.url: GARM's admin API, http(s)://host[:port]")
    if not (isinstance(c.get("username"), str) and c["username"]):
        out.append("controller.username: GARM's admin login")
    for key in ("password", "jwt_secret", "db_passphrase"):
        if not _secret(c.get(key)):
            out.append("controller.%s: a reference, {\"secret\": \"<name>\"}, never a value" % key)
    if "metrics_token" in c and not _secret(c["metrics_token"]):
        out.append("controller.metrics_token: a reference to a `garm-cli metrics-token create` token, never a value")
    if not _int(c.get("job_age_backoff_s"), 1):
        out.append("controller.job_age_backoff_s: seconds, 1 or more")
    if c.get("balancer") not in ("pack", "roundrobin"):
        out.append("controller.balancer: pack or roundrobin")
    if "port" in c and not (_int(c["port"], 1) and c["port"] <= 65535):
        out.append("controller.port: a port, 1 to 65535")
    if "bind" in c and not (isinstance(c["bind"], str) and c["bind"]):
        out.append("controller.bind: an address")
    for key in ("config_dir", "secrets_dir", "providers_dir", "db_file"):
        if key in c and not (isinstance(c[key], str) and c[key].startswith("/")):
            out.append("controller.%s: an absolute path" % key)
    return out


def _validate_provider(name, pv):
    out = []
    if not NAME_RE.fullmatch(name):
        out.append("providers.%s: a name of lower-case letters, digits and '-'" % name)
    if not isinstance(pv, dict) or pv.get("kind") not in PROVIDER_KINDS:
        return out + ["providers.%s.kind: incus or gcp" % name]
    known = {"kind", *SECRET_FILE_FIELDS[pv["kind"]], *PLAIN_FIELDS[pv["kind"]]}
    for k in sorted(set(pv) - known):
        out.append("providers.%s.%s: not a field of the %s provider here" % (name, k, pv["kind"]))
    for k in SECRET_FILE_FIELDS[pv["kind"]]:
        if k in pv and not _secret(pv[k]):
            out.append("providers.%s.%s: a reference, {\"secret\": \"<name>\"}, never a value" % (name, k))
    for k in PLAIN_FIELDS[pv["kind"]]:
        if k not in pv:
            continue
        if k in BOOL_FIELDS:
            if not isinstance(pv[k], bool):
                out.append("providers.%s.%s: true or false" % (name, k))
        elif not (isinstance(pv[k], str) and pv[k]):
            out.append("providers.%s.%s: a word" % (name, k))
    if pv["kind"] == "incus" and not pv.get("unix_socket_path"):
        # garm-provider-incus v0.1.6's own Validate: a socket, or an https address with a client certificate
        if not (isinstance(pv.get("url"), str) and pv["url"].lower().startswith("https://")):
            out.append("providers.%s.url: an https address, or unix_socket_path (the provider refuses another)" % name)
        elif not all(k in pv for k in ("client_certificate", "client_key")):
            out.append("providers.%s: an https url needs client_certificate and client_key (the provider refuses "
                       "it without)" % name)
    if pv["kind"] == "incus" and pv.get("instance_type", "container") not in INCUS_TYPES:
        out.append("providers.%s.instance_type: container (the default here) or virtual-machine" % name)
    if pv["kind"] == "gcp":
        for k in ("project_id", "zone", "network_id", "subnetwork_id"):
            if not (isinstance(pv.get(k), str) and pv[k]):
                out.append("providers.%s.%s: a word" % (name, k))
    return out


def _validate_host(name, h, providers):
    if not isinstance(h, dict) or h.get("class") not in CLASSES:
        return ["hosts.%s.class: fixed, slow or rented" % name]
    out = []
    provider = h.get("provider")
    if not isinstance(provider, str) or provider not in providers:
        out.append("hosts.%s.provider: a provider the file names" % name)
    else:
        # a class is a kind of capacity: cores on an Incus host, quota rows on a GCP project
        kind = providers[provider].get("kind") if isinstance(providers[provider], dict) else None
        want = "gcp" if h["class"] == "rented" else "incus"
        if kind in PROVIDER_KINDS and kind != want:
            out.append("hosts.%s.class: %s needs an %s provider; %s is %s" % (name, h["class"], want, provider, kind))
    if h["class"] == "rented":
        q = h.get("quota")
        if not (isinstance(q, dict) and all(_int(q.get(k)) for k in ("cpus", "addresses", "instances"))):
            out.append("hosts.%s.quota: cpus, addresses and instances, each a count GARM may use" % name)
        return out
    if not _int(h.get("cores"), 1):
        out.append("hosts.%s.cores: physical cores, 1 or more" % name)
    if h.get("ram_gb") is not None and not (_num(h["ram_gb"]) and h["ram_gb"] > 0):
        out.append("hosts.%s.ram_gb: GiB above 0, or null where unread" % name)
    need = h.get("runner_need_gb_p90")
    if need is not None and not (_num(need) and need > 0):
        out.append("hosts.%s.runner_need_gb_p90: a runner's measured 7-day p90 anon plus shmem, GiB" % name)
    return out


# A misspelled key would be dropped without a word (`enable: false` creating an enabled pool): refused, as a
# provider's unknown field is; a key starting with '_' is a note.
POOL_KEYS = {"name", "host", "flavor", "image", "os_arch", "priority", "max", "min_idle", "tags", "arch_tags",
               "enabled", "canary", "extra_specs", "drained_from", "meter_disabled"}


def _validate_pool(i, pl, seen, hosts, flavors):
    where = "pools[%d]" % i
    if not isinstance(pl, dict):
        return ["%s: an object" % where]
    out = []
    name = pl.get("name")
    if not (isinstance(name, str) and NAME_RE.fullmatch(name)):
        out.append("%s.name: lower-case letters, digits and '-', 2 to 31 (GARM's runner prefix)" % where)
    elif name in seen:
        out.append("%s.name: %s twice" % (where, name))
    else:
        seen.add(name)
        where = "pool %s" % name
    for k in sorted(k for k in set(pl) - POOL_KEYS if not (isinstance(k, str) and k.startswith("_"))):
        out.append("%s.%s: not a pool field (a note's key starts with '_')" % (where, k))
    if not isinstance(pl.get("host"), str) or pl["host"] not in hosts:
        out.append("%s.host: a host the file names" % where)
    if not isinstance(pl.get("flavor"), str) or pl["flavor"] not in flavors:
        out.append("%s.flavor: a flavor the file names" % where)
    if not (isinstance(pl.get("image"), str) and pl["image"]):
        out.append("%s.image: a word" % where)
    if pl.get("os_arch") not in ARCHES:
        out.append("%s.os_arch: amd64 or arm64" % where)
    if not _int(pl.get("priority")):
        out.append("%s.priority: 0 or more" % where)
    if not _int(pl.get("max"), 1):
        out.append("%s.max: 1 or more (GARM refuses 0; a pool carrying nothing is `enabled: false`)" % where)
    if not _int(pl.get("min_idle")):
        out.append("%s.min_idle: 0 or more" % where)
    elif _int(pl.get("max"), 1) and pl["min_idle"] > pl["max"]:
        out.append("%s.min_idle: above its max (GARM refuses it)" % where)
    if not _words(pl.get("tags")):
        out.append("%s.tags: a list of words" % where)
    if pl.get("arch_tags") is not None and not (isinstance(pl["arch_tags"], list)
                                                and all(isinstance(x, str) and x for x in pl["arch_tags"])):
        out.append("%s.arch_tags: a list of words" % where)
    if "enabled" in pl and not isinstance(pl["enabled"], bool):
        out.append("%s.enabled: true or false" % where)
    if "canary" in pl and not isinstance(pl["canary"], bool):
        out.append("%s.canary: true or false" % where)
    if "meter_disabled" in pl and not isinstance(pl["meter_disabled"], bool):
        out.append("%s.meter_disabled: true or false" % where)
    if "extra_specs" in pl and not isinstance(pl["extra_specs"], dict):
        out.append("%s.extra_specs: an object" % where)
    if "drained_from" in pl and not _int(pl["drained_from"], 1):
        out.append("%s.drained_from: the max a drain started from, 1 or more" % where)
    return out


def tags_of(pool):
    """Every label a runner of POOL carries: its tags and, while a queued job still asks one, its arch tags."""
    return list(pool["tags"]) + [t for t in pool.get("arch_tags") or () if t.lower() not in lowered(pool["tags"])]


def enabled(pool):
    return pool.get("enabled", True) is True


def canary(pool):
    """A pool that carries a label no check asks (S9 move 2): never the share's labels, never a carrier for R2."""
    return pool.get("canary") is True


def carrying(doc):
    """The enabled pools that carry the share: canaries aside."""
    return [pl for pl in doc["pools"] if enabled(pl) and not canary(pl)]


def by_host(doc):
    out = {}
    for pl in doc["pools"]:
        out.setdefault(pl["host"], []).append(pl)
    return out


def provider_boundaries(pv):
    """Configured capacity identities, independent of provider name, credentials or network settings.
    Incus shares a physical host across its projects; GCP shares a project's quota across its zones."""
    if not isinstance(pv, dict):
        return []
    if pv.get("kind") == "gcp":
        project = pv.get("project_id")
        return [("gcp", project.lower())] if isinstance(project, str) and project else []
    if pv.get("kind") != "incus":
        return []
    endpoints = [("incus", key, incus_host(value) if key == "url" else os.path.normpath(value))
                 for key in ("url", "unix_socket_path")
                 if isinstance(value := pv.get(key), str) and value]
    return endpoints or [("incus", "default")]


def incus_host(url):
    """The physical host an Incus URL reaches: its hostname, case and a trailing dot folded, port and path
    dropped (two daemons on one host still share its cores); an unparseable URL keeps its folded text."""
    try:
        host = urllib.parse.urlsplit(url.strip()).hostname
    except ValueError:
        host = None
    return host.rstrip(".") if host else url.strip().rstrip("/").lower()


def host_provider_refusals(doc):
    """A provider name or endpoint must not grant a second host or quota allowance."""
    seen, boundaries, out = {}, {}, []
    hosts = doc.get("hosts")
    providers = doc.get("providers")
    providers = providers if isinstance(providers, dict) else {}
    for name, host in (hosts.items() if isinstance(hosts, dict) else ()):
        provider = host.get("provider") if isinstance(host, dict) else None
        if not isinstance(provider, str):
            continue
        if provider in seen:
            out.append("hosts.%s.provider: %s is already mapped to host %s: one provider must name one host"
                       % (name, provider, seen[provider]))
        seen[provider] = name
        for boundary in provider_boundaries(providers.get(provider)):
            if boundary in boundaries and boundaries[boundary][0] != provider:
                old_provider, old_host = boundaries[boundary]
                out.append("hosts.%s.provider: %s and %s (host %s) reach the same capacity boundary; "
                           "use one host/provider row for that physical host or project quota"
                           % (name, provider, old_provider, old_host))
            boundaries[boundary] = provider, name
    return out


def reopened(doc):
    """DOC with the pools the meter closed taken as enabled: they come back by themselves, so what may stand is
    judged with them on."""
    return dict(doc, pools=[dict(p, enabled=True) if p.get("meter_disabled") else p for p in doc["pools"]])


def checks(doc, routed=None, caps=(), pins=None):
    """What --garm apply refuses: a list of lines, empty when the file may be written.

    routed: the label sets the Linux share asks (the lane and its routing, ci-provider's routed_label_sets), None
    when the caller did not read them; caps: the checked capability vocabulary (.github/ci/linux-capabilities);
    pins: tools.json's `garm` section, against which the controller's version is held."""
    out = host_provider_refusals(doc)
    share = lowered(doc["share_labels"])
    host_words = {h.lower() for h in doc["hosts"]}
    for pl in doc["pools"]:
        have = lowered(tags_of(pl))
        if canary(pl):
            if share <= have:
                out.append("pool %s: a canary carrying the share's labels would take the share's jobs: give it a "
                           "label no check asks" % pl["name"])
            elif any(pool_job({"labels": want}, pl) for want in routed or ()):
                out.append("pool %s: a canary matches routed share labels: give it a label no check asks"
                           % pl["name"])
        elif not share <= have:
            out.append("pool %s: its tags lack the share's %s" % (pl["name"], ", ".join(sorted(share - have))))
        named = sorted(have & host_words)
        if named:
            out.append("pool %s: a tag names a host (%s): a label says what a runner can do, never where it is"
                       % (pl["name"], ", ".join(named)))
        if pl["min_idle"] and enabled(pl) and doc["hosts"][pl["host"]]["class"] != "fixed":
            out.append("pool %s: min_idle %d off a fixed host (only a fixed pool is kept warm; a rented one "
                       "would bill idle VMs)" % (pl["name"], pl["min_idle"]))
    # a disabled pool holds no capacity here; the runners still on it are transition_refusals' to count
    for host, pools in sorted(by_host(dict(doc, pools=[pl for pl in doc["pools"] if enabled(pl)])).items()):
        h = doc["hosts"][host]
        if h["class"] == "rented":
            out += quota_refusals(doc, host, pools)
        else:
            err = r6_refusal(doc, host, pools)
            if err:
                out.append(err)
    out += r2_refusals(doc, routed, caps)
    if pins is not None:
        want = (pins.get("garm") or {}).get("version")
        have = doc["controller"].get("garm")
        if have is not None and want and have != want:
            out.append("controller.garm says %s, tools.json pins %s: one of them moves first" % (have, want))
    return out


def r6_refusal(doc, host, pools):
    """R6 on a fixed or slow host: the summed max of its pools within its cores, and their memory within its RAM
    less 2 GB, each runner its measured p90 need, else its flavor's limit (runner_add's arithmetic)."""
    h = doc["hosts"][host]
    units = sum(pl["max"] for pl in pools)
    need = h.get("runner_need_gb_p90")
    # each pool's runners at their own size: the largest-sized pool is judged last, beside the others' sum
    sized = sorted(((int(math.ceil((need if need is not None else doc["flavors"][pl["flavor"]]["ram_gb"])
                                   * runner_add.GB)), pl["max"]) for pl in pools))
    unit_bytes, last = sized[-1]
    others = sum(b * n for b, n in sized[:-1])
    ram = None if h.get("ram_gb") is None else int(h["ram_gb"] * runner_add.GB)
    _, err = runner_add.r6_fit(host, units, h.get("cores"), ram, unit_bytes, existing_units=units - last,
                               installed_bytes=others,
                               unit_label="%s a runner%s" % (runner_add.format_gb(unit_bytes),
                                                             " (measured p90)" if need is not None else " (limit)"))
    return err


def quota_refusals(doc, host, pools):
    """A rented host's pools against its quota rows: vCPUs, instances and (one a VM) external addresses."""
    q = doc["hosts"][host]["quota"]
    pv = doc["providers"][doc["hosts"][host]["provider"]]
    vms = sum(pl["max"] for pl in pools)
    cpus = sum(pl["max"] * doc["flavors"][pl["flavor"]]["cpus"] for pl in pools)
    out = []
    names = ", ".join(pl["name"] for pl in pools)
    if cpus > q["cpus"]:
        out.append("host %s (%s): %d vCPUs at max, past its quota row of %d" % (host, names, cpus, q["cpus"]))
    if vms > q["instances"]:
        out.append("host %s (%s): %d VMs at max, past its quota row of %d instances" % (host, names, vms, q["instances"]))
    if pv.get("external_ip_access", True) and vms > q["addresses"]:
        out.append("host %s (%s): %d VMs at max, each an external address, past its quota row of %d"
                   % (host, names, vms, q["addresses"]))
    return out


def capacity_increases(changes):
    """Whether these writes can allocate new capacity before old runners have left."""
    for ch in changes:
        p, fields = ch.get("params") or {}, ch["fields"]
        if ch["verb"] == "create" and p.get("enabled"):
            return True
        if ch["verb"] == "update" and (p.get("enabled") is True or "flavor" in p or "extra_specs" in p
                or ("max_runners" in fields and p["max_runners"] > (fields["max_runners"][0] or 0))):
            return True
    return False


def transition_refusals(doc, garm_pools, instances):
    """R6 and quotas during apply, including pools the file removed. An enabled old pool can still fill to its
    max before its disable; a disabled one keeps its residents. A lowered max releases no room until runners
    actually leave. Retain old hosts/providers/flavors in the file until those allocations are gone."""
    proposed = {pl["name"]: pl for pl in doc["pools"]}
    view = dict(doc, pools=[], flavors=dict(doc["flavors"]))
    out = host_provider_refusals(doc)
    for gp in garm_pools:
        name = gp.get("runner_prefix") or "garm"
        pl = proposed.pop(name, None)
        residents = sum(i.get("status") != "deleted" for i in instances[gp["id"]])
        if pl and residents and pl["flavor"] != gp.get("flavor"):
            out.append("transition pool %s: cannot change flavor while %d resident runners remain; wait for them "
                       "to leave before changing flavor (their installed resource costs still apply)"
                       % (name, residents))
            continue
        current_max = gp.get("max_runners", 0)
        if not _int(current_max):
            out.append("transition pool %s: GARM's max is unreadable" % name)
            continue
        units = max(residents, current_max if gp.get("enabled") else 0, pl["max"] if pl and enabled(pl) else 0)
        if not units:
            continue
        hosts = [h for h, spec in doc["hosts"].items() if spec["provider"] == gp.get("provider_name")]
        host = pl["host"] if pl and pl["host"] in hosts else hosts[0] if len(hosts) == 1 else None
        old = doc["flavors"].get(gp.get("flavor"))
        if host is None or old is None:
            out.append("transition pool %s: retain its provider's unambiguous host and its flavor in the pools "
                       "file until its runners leave" % name)
            continue
        new = doc["flavors"][pl["flavor"]] if pl else old
        flavor = "transition-%s" % gp["id"]
        view["flavors"][flavor] = {k: max(old[k], new[k]) for k in ("cpus", "ram_gb")}
        view["pools"].append({"name": name, "host": host, "flavor": flavor, "max": units})
    view["pools"] += [pl for pl in proposed.values() if enabled(pl)]
    for host, pools in by_host(view).items():
        errors = quota_refusals(view, host, pools) if doc["hosts"][host]["class"] == "rented" else [
            r6_refusal(view, host, pools)]
        out += ["transition: %s; lower the old pool first and wait for sufficient runners to leave before adding "
                "replacement capacity" % err for err in errors if err]
    return out


def r2_refusals(doc, routed, caps):
    """R2: every label set the share asks is carried by an enabled pool, and one holding a routed capability by an
    enabled pool on a fixed host. A file with every pool disabled has GARM carry nothing, so the units outside it
    carry the share as today (S6 applies such a file): R2 is not judged there, and plan says so. A canary pool
    (S9 move 2) carries no share job, so it neither counts as a carrier nor opens R2."""
    if routed is None or not carrying(doc):
        return []
    caps = lowered(caps)
    out = []
    for want in routed:
        need = lowered(want)
        carriers = [pl for pl in carrying(doc) if need <= lowered(tags_of(pl))]
        if not carriers:
            out.append("R2: no enabled pool carries %s, which the share asks" % json.dumps(sorted(want)))
            continue
        asked = sorted(need & caps)
        if asked and not any(doc["hosts"][pl["host"]]["class"] == "fixed" for pl in carriers):
            out.append("R2: %s (the capability %s) has no fixed carrier: only %s, which GARM may be unable to "
                       "start" % (json.dumps(sorted(want)), ", ".join(asked), ", ".join(pl["name"] for pl in carriers)))
    return out


def want_params(doc, pool):
    """GARM's create parameters for POOL."""
    p = {"runner_prefix": pool["name"], "provider_name": doc["hosts"][pool["host"]]["provider"],
         "max_runners": pool["max"], "min_idle_runners": pool["min_idle"], "image": pool["image"],
         "flavor": pool["flavor"], "os_type": "linux", "os_arch": pool["os_arch"], "tags": tags_of(pool),
         "enabled": enabled(pool), "priority": pool["priority"], "extra_specs": pool.get("extra_specs") or {}}
    return p


def _have(garm_pool, key):
    v = garm_pool.get(key)
    if key == "tags":
        return sorted(lowered((t.get("name") if isinstance(t, dict) else t) for t in v or ()))
    if key == "extra_specs":
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                return v
        return v or {}
    if key in ("max_runners", "min_idle_runners", "priority"):
        return v or 0
    if key == "enabled":
        return bool(v)
    return v or ""


def plan(doc, garm_pools, repo_info=None, controller=None):
    """The changes that make GARM's pools the file's: a list of dicts, each {verb, name, id, fields} where
    fields maps a GARM key to (have, want). verb: create, update, disable (a pool GARM has and the file lacks:
    disabled, never deleted, as its busy runners finish), replace (a pool whose provider changed: GARM keeps a
    pool's provider, so the file's pool needs a new name), balancer and backoff (the repository's and the
    controller's settings)."""
    out = []
    mine = {}
    for gp in garm_pools:
        prefix = gp.get("runner_prefix") or "garm"
        mine.setdefault(prefix, []).append(gp)
    for pl in doc["pools"]:
        want = want_params(doc, pl)
        have = mine.pop(pl["name"], [])
        if len(have) > 1:
            out.append({"verb": "refuse", "name": pl["name"], "id": None,
                        "fields": {"pools": ([g.get("id") for g in have], "one")}})
            continue
        if not have:
            out.append({"verb": "create", "name": pl["name"], "id": None, "params": want,
                        "fields": {k: (None, want[k]) for _, k in POOL_FIELDS}})
            continue
        gp = have[0]
        if (gp.get("provider_name") or "") != want["provider_name"]:
            out.append({"verb": "replace", "name": pl["name"], "id": gp.get("id"),
                        "fields": {"provider_name": (gp.get("provider_name"), want["provider_name"])}})
            continue
        fields = {}
        for _, k in POOL_FIELDS:
            w = sorted(lowered(want[k])) if k == "tags" else want[k]
            h = _have(gp, k)
            if h != w:
                fields[k] = (h, w)
        if fields:
            params = {k: want[k] for k in fields}
            out += staged_update({"verb": "update", "name": pl["name"], "id": gp.get("id"),
                                  "params": params, "fields": fields})
    for prefix, gps in sorted(mine.items()):
        for gp in gps:
            if gp.get("enabled"):
                out.append({"verb": "disable", "name": prefix, "id": gp.get("id"), "params": {"enabled": False},
                            "fields": {"enabled": (True, False)}})
    c = doc["controller"]
    if repo_info is not None and (repo_info.get("pool_balancing_type") or "") != c["balancer"]:
        out.append({"verb": "balancer", "name": doc["repository"], "id": repo_info.get("id"),
                    "params": {"pool_balancer_type": c["balancer"]},
                    "fields": {"pool_balancing_type": (repo_info.get("pool_balancing_type") or "", c["balancer"])}})
    # GARM v0.2.2 omits the field when it is 0 (omitempty), so an absent one reads as 0
    if controller is not None and (controller.get("minimum_job_age_backoff") or 0) != c["job_age_backoff_s"]:
        out.append({"verb": "backoff", "name": "controller", "id": None,
                    "params": {"minimum_job_age_backoff": c["job_age_backoff_s"]},
                    "fields": {"minimum_job_age_backoff": (controller.get("minimum_job_age_backoff") or 0,
                                                           c["job_age_backoff_s"])}})
    return sorted(out, key=_write_order)


def staged_update(ch):
    """Add new labels before any capacity reduction or label removal, retaining old labels until then."""
    tags = ch["fields"].get("tags")
    if tags is None:
        return [ch]
    removing = lowered(tags[0]) - lowered(tags[1])
    adding = lowered(tags[1]) - lowered(tags[0])
    union = sorted(lowered(tags[0]) | lowered(tags[1]))
    params, fields = dict(ch["params"]), dict(ch["fields"])
    if removing:
        del params["tags"], fields["tags"]
        if adding:
            params["tags"], fields["tags"] = union, (tags[0], union)
    before = []
    if adding and _write_order(dict(ch, params=params, fields=fields)) == 2:
        before.append(dict(ch, params={"tags": params.pop("tags")}, fields={"tags": fields.pop("tags")}))
    if params:
        before.append(dict(ch, params=params, fields=fields))
    if removing:
        before.append(dict(ch, params={"tags": ch["params"]["tags"]}, fields={"tags": (union, tags[1])}))
    return before


def _write_order(ch):
    """Apply stops at its first failed write and keeps the ones before it: what adds carriage goes first (a create,
    an update that enables or raises), the repository's and controller's settings next, and what takes carriage
    away (an update that disables or lowers a max, a disable) last, so a refused create leaves the old pools as they
    were. sorted() keeps the file's order within each class."""
    if ch["verb"] in ("create", "refuse", "replace"):
        return 0
    if ch["verb"] == "disable":
        return 3
    if ch["verb"] == "update":
        p = ch.get("params") or {}
        have = ch["fields"]
        # Enabling a disabled replacement adds carriage even when its configured maximum falls.
        # Complete that whole update before another pool loses the capability it replaces.
        if p.get("enabled") is True:
            return 0
        if p.get("enabled") is False or ("max_runners" in have and (have["max_runners"][0] or 0) > p["max_runners"]) \
                or ("tags" in have and lowered(have["tags"][0]) - lowered(have["tags"][1])):
            return 2
        return 0
    return 1


def plan_lines(changes):
    if not changes:
        return ["GARM's pools are the file's: nothing to write"]
    out = []
    for ch in changes:
        fields = "; ".join("%s %s → %s" % (k, json.dumps(h), json.dumps(w)) for k, (h, w) in ch["fields"].items())
        out.append("%-8s %s%s: %s" % (ch["verb"], ch["name"], " (%s)" % ch["id"] if ch["id"] else "", fields))
    return out


def plan_refusals(changes):
    out = []
    for ch in changes:
        if ch["verb"] == "refuse":
            out.append("pool %s: GARM holds %d pools of that runner prefix (%s): one must go by hand"
                       % (ch["name"], len(ch["fields"]["pools"][0]), ", ".join(map(str, ch["fields"]["pools"][0]))))
        elif ch["verb"] == "replace":
            out.append("pool %s: its provider moves %s → %s, which GARM keeps for a pool's life: name the new "
                       "pool otherwise, and disable this one" % ((ch["name"],) + ch["fields"]["provider_name"]))
    return out


def drain_refusals(changes):
    """A drain only lowers an existing pool's max/min-idle; pending label or other edits need apply separately."""
    out = []
    for ch in changes:
        fields = ch["fields"]
        if ch["verb"] != "update" or set(fields) - {"max_runners", "min_idle_runners"}:
            out.append("R10: drain %s has pending non-capacity changes (%s): apply them separately before draining"
                       % (ch["name"], ", ".join(fields)))
        elif any(want > (have or 0) for have, want in fields.values()):
            out.append("R10: drain %s would raise capacity: reconcile the file with GARM before draining" % ch["name"])
    return out


def drain_target(doc, name, queued_share_jobs, live_max=0):
    """(new pool row, None) for `--garm drain NAME`: its max halved (rounded down, or up to R20's half for a fixed pool), min_idle held at or below it,
    `drained_from` kept from the first drain; or (None, why). R20: a fixed pool never below half of the max its
    drain started from while a share job is queued (queued_share_jobs: a count, None when unread, which refuses
    a fixed pool's drain past half). live_max is GARM's current maximum, read before choosing this target."""
    pools = [pl for pl in doc["pools"] if pl["name"] == name]
    if not pools:
        return None, "no pool %s in the pools file" % name
    pl = dict(pools[0])
    if pl["max"] <= 1:
        return None, ("pool %s is at max 1, GARM's least: to carry nothing it is `enabled: false` in the file and "
                      "`--garm apply`" % name)
    # a max raised by hand since the last drain (a file edit) starts a new drain: half of the max it stands at now
    start = max(pl.get("drained_from") or 0, pl["max"], live_max)
    new = pl["max"] // 2
    fixed = doc["hosts"][pl["host"]]["class"] == "fixed"
    half = int(math.ceil(start / 2.0))
    if fixed and new < half and queued_share_jobs != 0 and pl["max"] > half:
        new = half   # R20's floor: an odd max halves to its upper half while a job may be queued
    if fixed and new < half:
        if queued_share_jobs is None:
            return None, ("R20: pool %s is fixed, and the share's queued jobs could not be read: max %d → %d "
                          "would drain more than half its %d" % (name, pl["max"], new, start))
        if queued_share_jobs:
            return None, ("R20: pool %s is fixed and %d share job%s queued: max %d → %d would drain more than half "
                          "its %d; drain again once the queue is empty" % (
                              name, queued_share_jobs, " is" if queued_share_jobs == 1 else "s are",
                              pl["max"], new, start))
    pl["drained_from"] = start
    pl["max"] = new
    pl["min_idle"] = min(pl["min_idle"], new)
    return pl, None


def write_pool(path, doc, row, now=None, backup=True):
    """The pools file at PATH with ROW in place of its pool of that name: a dated backup beside it first, then an
    atomic replace, the read, compare and replace under one lock beside the file (two drains at once would
    otherwise both compare clean and the later replace drop the earlier row). Returns the backup's path, None
    without BACKUP (the meter's own marks: many a day, each one reversible and in its receipt)."""
    if os.path.islink(path):
        raise PoolsError("%s is a symlink: drain refuses to replace it; use its target path explicitly" % path)
    lock = os.path.join(os.path.dirname(os.path.abspath(path)), ".%s.lock" % os.path.basename(path))
    with open(lock, "a") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        return _write_pool_locked(path, doc, row, now, backup)


def _write_pool_locked(path, doc, row, now, backup):
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
        mode = stat.S_IMODE(os.fstat(fh.fileno()).st_mode)
    try:
        now_doc = json.loads(raw)
    except ValueError:
        now_doc = None
    if now_doc != doc:
        raise PoolsError("%s changed since it was read (another edit or drain): nothing written, drain again" % path)
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S")
    n, bak = 0, None
    while backup:
        bak = "%s.bak-%s%s" % (path, stamp, "-%d" % n if n else "")
        try:
            with open(bak, "x", encoding="utf-8") as fh:
                os.fchmod(fh.fileno(), mode)
                fh.write(raw)
            break
        except FileExistsError:
            n += 1
    new = dict(doc)
    new["pools"] = [row if pl["name"] == row["name"] else pl for pl in doc["pools"]]
    tmp = "%s.tmp.%d" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            os.fchmod(fh.fileno(), mode)
            fh.write(json.dumps(new, indent=2) + "\n")
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return bak


def pool_job(job, pool):
    """A queued job POOL's runners would take, by GARM's own rule: every label it asks is among the pool's tags."""
    labels = lowered(job.get("labels"))
    return bool(labels) and labels <= lowered(tags_of(pool))


def runner_drift(doc, garm_pools, runners, routed):
    """GitHub's runners against the file (G5): a list of lines, empty when clean. A GARM runner (one with GARM's
    pool label) carries its pool's tags exactly, GARM's own labels aside; a runner outside GARM that carries the
    labels of any actual routed job is drift unless `outside_garm` names its prefix, and then it carries that
    pool's tags. `routed` contains every effective routing row, including the bare light lane.
    Every configured tag is required. Additional labels are ignored only when GitHub marks them read-only."""
    out = []
    by_id = {gp.get("id"): gp.get("runner_prefix") or "garm" for gp in garm_pools}
    pools = {pl["name"]: pl for pl in doc["pools"]}
    share_asks = [lowered(ask) for ask in routed]
    for r in runners:
        name = r.get("name") or "?"
        labels = [lb.get("name", "") if isinstance(lb, dict) else str(lb) for lb in r.get("labels") or ()]
        have = lowered(lb for lb in labels if not GARM_LABEL_RE.match(lb))
        own = lowered(lb.get("name", "") if isinstance(lb, dict) else str(lb) for lb in r.get("labels") or ()
                      if not isinstance(lb, dict) or lb.get("type") != "read-only")
        own = {lb for lb in own if not GARM_LABEL_RE.match(lb)}
        pid = next((lb.split("=", 1)[1] for lb in labels if lb.lower().startswith("runner-pool-id=")), None)
        if pid is not None:
            prefix = by_id.get(pid)
            if prefix is None:
                out.append("runner %s: GARM's pool %s, which GARM no longer lists" % (name, pid))
            elif prefix not in pools:
                out.append("runner %s: of GARM's pool %s, which the pools file lacks" % (name, prefix))
            elif not lowered(tags_of(pools[prefix])) <= have or own - lowered(tags_of(pools[prefix])):
                out.append("runner %s (pool %s): labels %s, the file's tags %s" % (
                    name, prefix, json.dumps(sorted(have)), json.dumps(sorted(lowered(tags_of(pools[prefix]))))))
            continue
        kept = next((o for o in doc.get("outside_garm", []) if name.startswith(o["prefix"])), None)
        if kept is not None:
            want = lowered(tags_of(pools[kept["pool"]]))
            if not want <= have or own - want:
                out.append("runner %s (kept outside GARM, as pool %s): labels %s, the pool's tags %s" % (
                    name, kept["pool"], json.dumps(sorted(have)), json.dumps(sorted(want))))
        elif any(ask <= have for ask in share_asks):
            out.append("runner %s: carries the share's labels outside GARM and outside_garm (%s)" % (
                name, r.get("status") or "?"))
    return out


# ---- render: GARM's config and its providers', secrets by reference ----

def _toml(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[%s]" % ", ".join(_toml(x) for x in v)
    # TOML takes a character as itself, never JSON's surrogate pairs; DEL is the one it forbids raw
    return json.dumps(str(v), ensure_ascii=False).replace("\x7f", "\\u007f")


def secret_mark(name):
    """What render writes where a secret's value goes: the install (S6) puts the vault's value there."""
    return "@@secret:%s@@" % name


def render(doc):
    """{relative path: text} for GARM's config.toml, each provider's toml and secrets.txt (what the install fills
    and where). No secret's value is read or written: a value field holds its mark, a file field the path under
    controller.secrets_dir that the install writes."""
    c = doc["controller"]
    conf_dir = c.get("config_dir", "/etc/garm")
    sec_dir = c.get("secrets_dir", "/etc/garm/secrets")
    prov_dir = c.get("providers_dir", "/opt/garm/providers.d")
    secrets = [(c["jwt_secret"]["secret"], "garm/config.toml", "jwt_auth.secret", "value"),
               (c["db_passphrase"]["secret"], "garm/config.toml", "database.passphrase", "value")]
    files = {}
    lines = ["# Rendered by `ci-provider --garm render` from the pools file (%s); edit that file, not this one." % POOLS_KEY,
             "[default]", "enable_webhook_management = false", "",
             "[logging]", 'log_format = "text"', 'log_level = "info"', "",
             "[metrics]", "enable = true", "disable_auth = false", "",
             "[jwt_auth]", "secret = %s" % _toml(secret_mark(c["jwt_secret"]["secret"])), 'time_to_live = "8760h"', "",
             "[apiserver]", "bind = %s" % _toml(c.get("bind", "0.0.0.0")), "port = %d" % c.get("port", 9997),
             "use_tls = false", 'cors_origins = []', "  [apiserver.webui]", "  enable = false", "",
             "[database]", 'backend = "sqlite3"', "passphrase = %s" % _toml(secret_mark(c["db_passphrase"]["secret"])),
             "  [database.sqlite3]", "  db_file = %s" % _toml(c.get("db_file", "/var/lib/garm/garm.db")),
             "  busy_timeout_seconds = 5", ""]
    for name, pv in sorted(doc["providers"].items()):
        rel = "garm/providers.d/%s.toml" % name
        lines += ["[[provider]]", "name = %s" % _toml(name), 'provider_type = "external"',
                  "description = %s" % _toml(PROVIDER_SAYS % pv["kind"]),
                  "disable_jit_config = false", "  [provider.external]",
                  "  config_file = %s" % _toml(os.path.join(conf_dir, "providers.d", name + ".toml")),
                  "  provider_executable = %s" % _toml(os.path.join(prov_dir, "garm-provider-" + pv["kind"])), ""]
        body = ["# Rendered by `ci-provider --garm render`: the %s provider %s." % (pv["kind"], name)]
        for k in PLAIN_FIELDS[pv["kind"]]:
            if k in pv:
                body.append("%s = %s" % (k, _toml(pv[k])))
            elif (pv["kind"], k) == ("incus", "instance_type"):
                # the provider's own default is a VM, which a host without KVM cannot start
                body.append('instance_type = "container"')
            elif (pv["kind"], k) == ("gcp", "external_ip_access"):
                # the provider's own default is false (no address, so no road to GitHub without Cloud NAT);
                # the quota rows count one address a VM when the key is absent, and render says the same
                body.append("external_ip_access = true")
        for k in SECRET_FILE_FIELDS[pv["kind"]]:
            if k in pv:
                path = os.path.join(sec_dir, pv[k]["secret"])
                body.append("%s = %s" % (k, _toml(path)))
                secrets.append((pv[k]["secret"], rel, k, "file " + path))
        files[rel] = "\n".join(body) + "\n"
    files["garm/config.toml"] = "\n".join(lines)
    files["garm/secrets.txt"] = "".join("%s\t%s\t%s\t%s\n" % row for row in secrets)
    return files


# ---- GARM's admin API ----

class ApiError(Exception):
    """CODE: the HTTP status GARM refused with; None where no whole answer came (a write may have been taken)."""

    def __init__(self, why, code=None):
        super().__init__(why)
        self.code = code


class Api:
    """GARM's admin API at URL (v0.2.2: /api/v1/…), a bearer token a request."""

    def __init__(self, url, token=None, timeout=20):
        self.url, self.token, self.timeout = url.rstrip("/"), token, timeout

    def call(self, method, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self.url + "/api/v1" + path, data=body, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 — the file's own URL
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                detail = e.read()[:200].decode("utf-8", "replace")
            except (OSError, ValueError, http.client.HTTPException):   # a body cut short says only its code
                detail = ""
            raise ApiError("GARM %s %s: HTTP %s %s" % (method, path, e.code, detail), e.code) from None
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
            raise ApiError("GARM %s %s: %s" % (method, path, e)) from None
        try:
            return json.loads(raw) if raw.strip() else None
        except ValueError:
            raise ApiError("GARM %s %s: an answer that is no JSON" % (method, path)) from None

    def login(self, username, pw):
        got = self.call("POST", "/auth/login", {"username": username, "password": pw})
        if not isinstance(got, dict) or not got.get("token"):
            raise ApiError("GARM's login answered no token")
        self.token = got["token"]

    def repository(self, slug):
        got = self.call("GET", "/repositories")
        owner, name = slug.split("/", 1)
        hits = [r for r in got or () if isinstance(r, dict)
                and str(r.get("owner", "")).lower() == owner.lower() and str(r.get("name", "")).lower() == name.lower()]
        if len(hits) != 1:
            raise ApiError("GARM lists %d repositories named %s (it must hold exactly one)" % (len(hits), slug))
        return hits[0]

    def pools(self, repo_id):
        got = self.call("GET", "/repositories/%s/pools" % repo_id)
        if not isinstance(got, list):
            raise ApiError("GARM's pool list is no list")
        # v0.2.2's list queries Omit("extra_specs") (database/sql/pools.go) and only a pool read by id carries them:
        # without this read a plan sees {} and updates every pool with extra specs at each apply (S6, 2026-12-11)
        for gp in got:
            if isinstance(gp, dict) and not gp.get("extra_specs") and gp.get("id"):   # absent (omitempty) or null
                one = self.call("GET", "/pools/%s" % gp["id"])
                if not isinstance(one, dict):
                    raise ApiError("GARM's pool %s is unreadable" % gp["id"])
                if "extra_specs" in one:
                    gp["extra_specs"] = one["extra_specs"]
        return got

    def kinds(self, pools):
        """POOLS, each with the kind of provider GARM runs it on noted (`provider_kind`): its running config's word,
        whatever an edit not applied yet, or a refused one, makes of the pools file. A provider list that does not
        read, or a description render() did not write, notes nothing."""
        try:
            rows = self.call("GET", "/providers")
        except ApiError:
            rows = None
        says = {PROVIDER_SAYS % kind: kind for kind in PROVIDER_KINDS}
        got = {str(p.get("name")): says.get(str(p.get("description")))
               for p in (rows if isinstance(rows, list) else []) if isinstance(p, dict)}
        for gp in pools:
            if isinstance(gp, dict) and got.get(str(gp.get("provider_name"))):
                gp["provider_kind"] = got[str(gp["provider_name"])]
        return pools

    def controller(self):
        got = self.call("GET", "/controller")
        if not isinstance(got, dict):
            raise ApiError("GARM's controller info is no object")
        return got

    def instances(self, pool_id):
        if not isinstance(pool_id, str) or not pool_id:
            raise ApiError("GARM's pool has no id for its instance read")
        got = self.call("GET", "/pools/%s/instances" % pool_id)
        if not isinstance(got, list) or any(not isinstance(i, dict) or not i.get("id") for i in got):
            raise ApiError("GARM's instances for pool %s are unreadable" % pool_id)
        return got

    def write(self, repo_id, ch):
        if ch["verb"] == "create":
            return self.call("POST", "/repositories/%s/pools" % repo_id, ch["params"])
        if ch["verb"] in ("update", "disable"):
            return self.call("PUT", "/pools/%s" % ch["id"], ch["params"])
        if ch["verb"] == "balancer":
            return self.call("PUT", "/repositories/%s" % repo_id, ch["params"])
        if ch["verb"] == "backoff":
            return self.call("PUT", "/controller", ch["params"])
        raise ApiError("no write for %s" % ch["verb"])
