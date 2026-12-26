"""Matrix include rows for Linux suite routing, shared by PRs and nightly runs.

The routing file (linux-fast.json) names the heavy suites, the capability (or temporary
architecture label) they ask for, and optional rest_labels. Non-architecture labels are
checked against linux-capabilities in the same policy directory (ci-solid S3, R1).

Every requested id gets an include row, bare-lane ids included, so the matrix include list
is never empty. Setting CI_LINUX_ROUTING=off routes every id onto the bare share lane with
no commit (R4). Any routing error (missing or broken file, unknown capability, invalid
input) warns on stderr, routes every id by the share's labels and exits 0 (R19).
"""
import json
import os
import re
import sys
from pathlib import Path


HOSTED_IMAGE = re.compile(r"^(ubuntu|macos|windows)-[\w.-]+$", re.I)   # ci-provider's
AUTOMATIC = {"x64", "arm", "arm64"}   # GitHub's architecture labels: temporary proxy until S9
CAP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def words(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(v, str) and v.strip() == v and v for v in value)
            and len({v.lower() for v in value}) == len(value))


def read_list(path):
    entries = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        item = line.split("#", 1)[0].strip()
        if item:
            entries.append(item)
    return entries


def load_capabilities(path):
    """Checked capability vocabulary from linux-capabilities; empty set when absent (pre-S3 base)."""
    p = Path(path)
    if not p.exists() and not p.is_symlink():
        return set()
    entries = read_list(p)
    if not entries:
        return set()
    seen = set()
    for item in entries:
        low = item.lower()
        if not CAP_RE.fullmatch(item) or low in AUTOMATIC or low in seen:
            raise ValueError("linux-capabilities has invalid or duplicate capability %r" % item)
        seen.add(low)
    return seen


def parse_base(raw_runs):
    base = json.loads(raw_runs) if raw_runs else "ubuntu-latest"
    if not ((isinstance(base, str) and base.strip() == base and base) or words(base)):
        raise ValueError("CI_LINUX_RUNS_ON must be an image or a nonempty label list")
    return base


def bare_rows(ids, base=None):
    if base is None:
        return [{"id": i} for i in ids]
    encoded = json.dumps(base)
    return [{"id": i, "runs_on": encoded} for i in ids]


def apply_extras(base, extras):
    have = {b.lower() for b in base}
    # A lane already pinned to an architecture keeps it: a second architecture matches no runner;
    # a custom capability (e.g. linux-heavy) still attaches to an arch-pinned lane.
    pinned = bool(have & AUTOMATIC)
    added = [v for v in extras if v.lower() not in have and not (pinned and v.lower() in AUTOMATIC)]
    return base + added


def validate_policy(policy, policy_known, capabilities):
    if (not isinstance(policy, dict) or type(policy.get("enabled")) is not bool
            or not words(policy.get("suites")) or not set(policy["suites"]) <= policy_known
            or not words(policy.get("labels"))):
        raise ValueError("linux-fast.json needs enabled (boolean), known suites and extra labels")
    rest = policy.get("rest_labels", [])
    if rest != [] and not words(rest):
        raise ValueError("linux-fast.json's rest_labels must be distinct labels, or empty")
    if {v.lower() for v in rest} & {v.lower() for v in policy["labels"]}:
        raise ValueError("linux-fast.json's rest_labels must not share a label with labels: the pools would overlap")
    allowed = AUTOMATIC | {c.lower() for c in capabilities}
    for group in (policy["labels"], rest):
        if not group:
            continue
        unknown = sorted(v for v in group if v.lower() not in allowed)
        if unknown:
            raise ValueError("linux-fast.json names unknown capability %s" % ", ".join(unknown))
        arches = [v for v in group if v.lower() in AUTOMATIC]
        caps = [v for v in group if v.lower() not in AUTOMATIC]
        if len(arches) > 1 or len(caps) > 1 or (arches and caps):
            raise ValueError("linux-fast.json's labels must name one capability or one architecture label")


def plan_rows(ids, raw_runs, policy, known, capabilities=None, policy_known=None, routing_var=""):
    """Return (rows, warning): one row per requested id; warning is None when valid."""
    if not words(ids):
        return [], "suite ids must be a nonempty list of distinct strings"
    try:
        base = parse_base(raw_runs)
    except (ValueError, TypeError) as e:
        return bare_rows(ids, None), str(e)
    if (routing_var or "").strip().lower() == "off":
        return bare_rows(ids, base), None
    if known is None or not set(ids) <= known:
        return bare_rows(ids, base), "suite ids must be distinct ids from linux-ids"
    pknown = known if policy_known is None else policy_known
    if pknown is None:
        return bare_rows(ids, base), "policy linux-ids is unreadable"
    if capabilities is None:
        try:
            capabilities = load_capabilities(Path(__file__).resolve().parent / "linux-capabilities")
        except (OSError, ValueError, UnicodeDecodeError) as e:
            return bare_rows(ids, base), str(e)
    try:
        validate_policy(policy, pknown, capabilities)
    except ValueError as e:
        return bare_rows(ids, base), str(e)
    if not policy["enabled"] or not isinstance(base, list) or (len(base) == 1 and HOSTED_IMAGE.match(base[0])):
        return bare_rows(ids, base), None
    heavy = set(policy["suites"])
    fast = json.dumps(apply_extras(base, policy["labels"]))
    rest = policy.get("rest_labels", [])
    other = json.dumps(apply_extras(base, rest) if rest else base)
    return [{"id": i, "runs_on": fast if i in heavy else other} for i in ids], None


def include_rows(ids, raw_runs, policy, known, capabilities=None, policy_known=None, routing_var=""):
    rows, warning = plan_rows(ids, raw_runs, policy, known, capabilities=capabilities,
                              policy_known=policy_known, routing_var=routing_var)
    if warning:
        print("linux-routing: warning: %s" % warning, file=sys.stderr)
    return rows


def parse_args(argv):
    here = Path(__file__).resolve().parent
    ids_raw = None
    policy_dir = here
    head_ids = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--policy-dir":
            if i + 1 >= len(argv):
                raise ValueError("--policy-dir needs a directory")
            policy_dir = Path(argv[i + 1])
            i += 2
        elif arg == "--head-ids":
            if i + 1 >= len(argv):
                raise ValueError("--head-ids needs a file path")
            head_ids = Path(argv[i + 1])
            i += 2
        elif arg.startswith("-"):
            raise ValueError("unknown option %s" % arg)
        elif ids_raw is None:
            ids_raw = arg
            i += 1
        else:
            raise ValueError("usage: linux-routing.py '<JSON suite ids>' [--policy-dir DIR] [--head-ids FILE]")
    if ids_raw is None:
        raise ValueError("usage: linux-routing.py '<JSON suite ids>' [--policy-dir DIR] [--head-ids FILE]")
    return ids_raw, policy_dir, (head_ids if head_ids is not None else policy_dir / "linux-ids")


def warn(message):
    print("linux-routing: warning: %s" % message, file=sys.stderr)


def main(argv=None):
    raw_runs = os.environ.get("CI_LINUX_RUNS_ON", "")
    routing_var = os.environ.get("CI_LINUX_ROUTING", "")
    try:
        ids_raw, policy_dir, head_ids_path = parse_args(sys.argv[1:] if argv is None else argv)
        ids = json.loads(ids_raw)
    except (ValueError, TypeError) as e:
        warn(e)
        print("[]")
        return 0
    if not words(ids):
        warn("suite ids must be a nonempty list of distinct strings")
        print("[]")
        return 0
    try:
        base = parse_base(raw_runs)
    except (ValueError, TypeError) as e:
        warn(e)
        print(json.dumps(bare_rows(ids, None)))
        return 0
    if routing_var.strip().lower() == "off":
        print(json.dumps(bare_rows(ids, base)))
        return 0
    try:
        known = set(read_list(head_ids_path))
        policy_known = set(read_list(policy_dir / "linux-ids"))
        capabilities = load_capabilities(policy_dir / "linux-capabilities")
        policy = json.loads((policy_dir / "linux-fast.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as e:
        warn(e)
        print(json.dumps(bare_rows(ids, base)))
        return 0
    rows, warning = plan_rows(ids, raw_runs, policy, known, capabilities=capabilities,
                              policy_known=policy_known, routing_var=routing_var)
    if warning:
        warn(warning)
    print(json.dumps(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
