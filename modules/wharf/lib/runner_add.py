"""Helpers for `ci-provider --runner add`, R6 capacity gating, and VM/host provisioning."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import shlex
import subprocess
import tempfile

MOD = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TEMPLATES_DIR = os.path.join(MOD, "templates", "runner")
GB = 1024 ** 3
MB = 1024 ** 2
RESERVE_BYTES = 2 * GB
SAFE_ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SLOTS_KEY = "wharf/linux-runner-slots"
LOCAL_ALIAS_KEY = "wharf/ci-runner-local"
LOCAL_ALIAS_RE = re.compile(r"^[A-Za-z0-9._@-]+$")
SLOTS_COUNT_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")
RUNNER_LIMITS_LINE = re.compile(r"^cpus=([1-9][0-9]{0,2}(?:\.[0-9]{1,2})?|0\.[0-9]{1,2}),memory=([1-9][0-9]{0,6}[mg])$")
DEFAULT_IDENTITY_NAMES = frozenset({
    "id_rsa", "id_ecdsa", "id_ecdsa_sk", "id_ed25519", "id_ed25519_sk", "id_xmss", "id_dsa",
})
PUBKEY_LINE_RE = re.compile(
    r"^(?:ssh-(?:ed25519|rsa)|ecdsa-sha2-nistp(?:256|384|521)|"
    r"sk-(?:ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com) [A-Za-z0-9+/]+=*(?: [^\x00-\x1f]*)?$"
)


def parse_mem_bytes(spec: str) -> int:
    """Parse a runner memory limit like '12g' or '512m' into binary bytes."""
    m = re.fullmatch(r"([1-9][0-9]{0,6})([mg])", spec.strip())
    if not m:
        raise ValueError(f"unsupported memory limit {spec!r}")
    return int(m.group(1)) * (GB if m.group(2) == "g" else MB)


def format_gb(n: object) -> str:
    """Format byte counts cleanly in binary GB (GiB)."""
    if not isinstance(n, int) or n < 0:
        return "?"
    val = n / GB
    return f"{int(val)} GB" if abs(val - round(val)) < 0.05 else f"{val:.1f} GB"


def parse_host_limits(lines: list[str]) -> dict[str, tuple[int, str, str, str | None]]:
    """Strict host policies: an explicit unit ceiling, per-container CPU/memory caps and, where the line ends
    `,work=<n>g|m`, the size of the tmpfs the job work dir lives in (None without: the work dir stays on disk).
    The tmpfs is charged to the container's memory cgroup, so it must sit below the line's memory (the rest is the
    job's processes'); 256m at least."""
    policies = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        host, _, value = line.partition(":")
        units, _, limits = value.partition(",")
        work = re.fullmatch(r"(.*),work=([1-9][0-9]{0,6}[mg])", limits)
        if work:
            limits, work = work[1], work[2]
        match = RUNNER_LIMITS_LINE.fullmatch(limits)
        if (not SAFE_ALIAS_RE.fullmatch(host) or not re.fullmatch(r"units=[1-9][0-9]{0,3}", units)
                or not match or float(match[1]) <= 0 or parse_mem_bytes(match[2]) < 512 * MB
                or (work and not 256 * MB <= parse_mem_bytes(work) < parse_mem_bytes(match[2]))):
            raise ValueError("want `<host>:units=<1-9999>,cpus=<cores>,memory=<n>g|m[,work=<n>g|m]` "
                             "(memory 512m at least; work 256m at least and below memory), got %r" % line)
        if host in policies:
            raise ValueError("duplicate host %r" % host)
        policies[host] = (int(units[6:]), match[1], match[2], work or None)
    return policies


def read_slots_entries(path: str) -> list[tuple[str, int]]:
    """Read `<host>:<n>` pairs from wharf/linux-runner-slots in listed order."""
    if not path or not os.path.isfile(path):
        return []
    out: list[tuple[str, int]] = []
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
    except (OSError, ValueError):   # ValueError: a byte that is not UTF-8 (help is built for every verb)
        return []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        h, _, n = line.partition(":")
        h, n = h.strip(), n.strip()
        if h and re.fullmatch(r"[1-9][0-9]*", n):
            out.append((h, int(n)))
    return out


def hosts_from_slots(path: str) -> list[str]:
    """Unique Linux runner hosts listed in wharf/linux-runner-slots, preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for host, _ in read_slots_entries(path):
        if host not in seen:
            seen.add(host)
            out.append(host)
    return out


class SlotsError(ValueError):
    """Unreadable, malformed, or ambiguous wharf/linux-runner-slots resolution."""

    def __init__(self, message: str, kind: str = "fault") -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class SlotsEntry:
    """One parsed `<host>:<value>` entry from a live or base slots file."""
    key: str
    raw_value: str
    count: int | None
    source: str
    path: str
    line_index: int
    end_line: int
    note: str = ""
    inline_shared: bool = False

    @property
    def split(self) -> bool:
        return self.end_line > self.line_index

    @property
    def writable(self) -> bool:
        return not self.split and not self.inline_shared


@dataclass(frozen=True)
class LocalRunnerMapping:
    """Local fleet-host to runner-SSH-alias pairing from `wharf/ci-runner-local`."""
    fleet_host: str | None
    local_alias: str | None
    error: str | None = None
    error_kind: str | None = None
    concerned: frozenset[str] = frozenset()

    def match_keys(self, alias: str) -> tuple[tuple[str, ...], bool]:
        """Return `(lowercased keys to match, paired_local)` or raise `SlotsError` if concerned by a fault."""
        query = alias.lower()
        if self.error_kind == "unreadable":
            raise SlotsError(f"{SLOTS_KEY}: {self.error}", kind="unreadable")
        if self.error_kind == "local_mapping":
            if query in self.concerned:
                raise SlotsError(f"{SLOTS_KEY}: ambiguous local mapping in {self.error}", kind="local_mapping")
            return (query,), False
        if self.fleet_host and self.local_alias:
            pair = (self.fleet_host.lower(), self.local_alias.lower())
            if query in pair:
                return ((pair[0],) if pair[0] == pair[1] else pair), True
        return (query,), False


@dataclass(frozen=True)
class SlotsResolution:
    """Read-only resolution of `wharf/linux-runner-slots` for one queried alias."""
    alias: str
    count: int
    source: str
    winner: SlotsEntry | None
    base_entry: SlotsEntry | None
    matched_keys: tuple[str, ...]
    local_alias: str | None = None
    fleet_host: str | None = None


def norm_fleet_host(name: object) -> str:
    """Normalize a fleet host name as `regatta limit` does."""
    return re.sub(r"[^a-z0-9-]", "-", str(name or "").lower()).strip("-")


def validate_slots_alias(alias: object) -> str:
    """Validate an alias queried against `wharf/linux-runner-slots`."""
    if not isinstance(alias, str) or not alias or alias.startswith("-") or alias in (".", "..") or not LOCAL_ALIAS_RE.fullmatch(alias):
        raise SlotsError(
            f"{SLOTS_KEY}: invalid host alias {alias!r}: want a single ssh alias or fleet host name",
            kind="alias",
        )
    return alias


def _dangling_ancestor(path: str) -> str | None:
    """Return the first dangling symlink along every path segment of `path`, or None."""
    if not path:
        return None
    parts = [p for p in path.split(os.sep) if p]
    cur = os.sep if path.startswith(os.sep) else ""
    for part in parts:
        cur = (os.sep + part) if cur == os.sep else (os.path.join(cur, part) if cur else part)
        if os.path.islink(cur) and not os.path.exists(cur):
            return cur
    return None


def _read_config_text(path: str, label: str) -> str | None:
    """Read a config file as UTF-8 (dropping any BOM), returning None when absent and raising SlotsError if unreadable."""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return fh.read()
    except FileNotFoundError as exc:
        broken = _dangling_ancestor(path)
        if broken is not None:
            raise SlotsError(f"{label} ({broken}) is an unreadable link", kind="unreadable") from exc
        return None
    except UnicodeDecodeError as exc:
        raise SlotsError(f"{label} ({path}) is unreadable (not UTF-8)", kind="unreadable") from exc
    except OSError as exc:
        raise SlotsError(f"{label} ({path}) is unreadable ({exc.strerror or type(exc).__name__})",
                         kind="unreadable") from exc


def read_local_runner_mapping(config_dir: str, fleet_host: object = None) -> LocalRunnerMapping:
    """Read `wharf/ci-runner-local` validated as reef validates it, paired with the normalized fleet host name."""
    norm = norm_fleet_host(fleet_host) or None
    path = os.path.join(config_dir, LOCAL_ALIAS_KEY)
    try:
        raw = _read_config_text(path, LOCAL_ALIAS_KEY)
    except SlotsError as exc:
        return LocalRunnerMapping(norm, None, error=str(exc), error_kind="unreadable")
    if raw is None:
        return LocalRunnerMapping(norm, None)
    vals = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not vals:
        return LocalRunnerMapping(norm, None)
    if (len(vals) == 1 and not vals[0].startswith("-") and vals[0] not in (".", "..")
            and LOCAL_ALIAS_RE.fullmatch(vals[0])):
        return LocalRunnerMapping(norm, vals[0])
    concerned: set[str] = {norm} if norm else set()
    for line in vals:
        concerned.add(line.lower())
        head = line.partition("#")[0]
        for tok in re.findall(r"[A-Za-z0-9._@-]+", head):
            concerned.add(tok.lower())
    return LocalRunnerMapping(
        norm, None,
        error=f"{LOCAL_ALIAS_KEY} ({path}) holds {' '.join(vals)!r}: want one ssh alias",
        error_kind="local_mapping",
        concerned=frozenset(concerned),
    )


def _split_slots_line(raw: str) -> tuple[list[str], str]:
    """Split one slots line into `(head_tokens, raw_note)`, cutting at the first token opening with `#` or `(`."""
    head: list[str] = []
    for match in re.finditer(r"\S+", raw):
        tok = match.group(0)
        if tok.startswith(("#", "(")):
            return head, raw[match.start():].rstrip()
        head.append(tok)
    return head, ""


def parse_slots_text(text: str, source: str, path: str) -> list[SlotsEntry]:
    """Parse one `wharf/linux-runner-slots` file (live or base) into ordered `SlotsEntry` items."""
    stream: list[tuple[int, str, str, bool]] = []
    saw_comment = False
    for idx, raw in enumerate(text.splitlines()):
        head, note = _split_slots_line(raw)
        if not head:
            saw_comment = saw_comment or bool(note)
            continue
        for pos, tok in enumerate(head):
            stream.append((idx, tok, note if pos == len(head) - 1 else "", saw_comment if pos == 0 else False))
        saw_comment = False

    # Each pending row: (key, vals, start_line, [end_line], [note])
    pending: list[tuple[str, list[str], int, list[int], list[str]]] = []
    stray_lines: set[int] = set()
    cur: tuple[str, list[str], int, list[int], list[str]] | None = None
    j = 0
    while j < len(stream):
        idx, tok, line_note, after_comment = stream[j]
        next_tok = stream[j + 1] if j + 1 < len(stream) else None
        prev_same_line = j > 0 and stream[j - 1][0] == idx
        if ":" in tok and not tok.startswith(":"):
            key, _, val = tok.partition(":")
            cur = (key, [val] if val else [], idx, [idx], [line_note])
            pending.append(cur)
            cur = None if line_note else cur
            j += 1
        elif (":" not in tok and not line_note and next_tok is not None
              and next_tok[1].startswith(":") and not next_tok[3]
              and not (next_tok[0] > idx and (prev_same_line or (cur is not None and not cur[1])))):
            idx2, tok2, line_note2, _ = next_tok
            val = tok2[1:]
            cur = (tok, [val] if val else [], idx, [idx2], [line_note2])
            pending.append(cur)
            cur = None if line_note2 else cur
            j += 2
        else:
            if cur is not None:
                _, vals, _, end_box, note_box = cur
                if (after_comment and vals) or (idx > end_box[0] and vals and tok.startswith(":")):
                    cur = None
                    stray_lines.add(idx)
                else:
                    vals.append(tok)
                    end_box[0] = idx
                    if line_note:
                        note_box[0] = line_note
                        cur = None
            else:
                stray_lines.add(idx)
            j += 1

    line_hits: dict[int, int] = {}
    for _, _, start_i, end_box, _ in pending:
        for ln in range(start_i, end_box[0] + 1):
            line_hits[ln] = line_hits.get(ln, 0) + 1

    entries: list[SlotsEntry] = []
    for key, vals, start_i, end_box, note_box in pending:
        raw_value = " ".join(vals)
        count = int(raw_value) if SLOTS_COUNT_RE.fullmatch(raw_value) else None
        shared = any(line_hits.get(ln, 0) > 1 or ln in stray_lines for ln in range(start_i, end_box[0] + 1))
        entries.append(SlotsEntry(key, raw_value, count, source, path, start_i, end_box[0], note_box[0], shared))
    return entries


def read_slots_layer(path: str, source: str) -> list[SlotsEntry]:
    """Read and parse one slots layer file (`live` or `base`); absent returns `[]`, unreadable raises `SlotsError`."""
    raw = _read_config_text(path, SLOTS_KEY)
    return [] if raw is None else parse_slots_text(raw, source, path)


def resolve_slots(config_dir: str, alias: str, fleet_host: object = None,
                  live_dir: str = "live") -> SlotsResolution:
    """Resolve `wharf/linux-runner-slots` for ALIAS: live first across both local spellings, then base, then 1."""
    clean_alias = validate_slots_alias(alias)
    mapping = read_local_runner_mapping(config_dir, fleet_host=fleet_host)
    matched_keys, paired = mapping.match_keys(clean_alias)
    live_entries = read_slots_layer(os.path.join(config_dir, live_dir, SLOTS_KEY), "live")
    base_entries = read_slots_layer(os.path.join(config_dir, SLOTS_KEY), "base")

    key_set = set(matched_keys)
    live_hit = next((e for e in live_entries if e.key.lower() in key_set), None)
    base_hit = next((e for e in base_entries if e.key.lower() in key_set), None)
    winner = live_hit if live_hit is not None else base_hit
    local_alias = mapping.local_alias if paired else None
    fleet_name = mapping.fleet_host if paired else None

    if winner is None:
        return SlotsResolution(clean_alias, 1, "default", None, None, matched_keys, local_alias, fleet_name)
    if winner.count is None:
        raise SlotsError(
            f"{SLOTS_KEY}: {winner.path}:{winner.line_index + 1} has invalid slot count "
            f"{winner.raw_value!r} for {winner.key!r} (want 0 or a positive integer)",
            kind="malformed",
        )
    return SlotsResolution(clean_alias, winner.count, winner.source, winner, base_hit,
                           matched_keys, local_alias, fleet_name)


def wants_slots_dispatch(argv: list[str] | tuple[str, ...]) -> bool:
    """True when `argv` names `--runner slots`/`--runner=slots` before `--` and is not a clean help request."""
    tokens = list(argv)
    before_dd = tokens[:tokens.index("--")] if "--" in tokens else tokens
    if ("--runner=slots" not in before_dd
            and not any(before_dd[i:i + 2] == ["--runner", "slots"] for i in range(len(before_dd) - 1))):
        return False
    help_idx = min((i for i, tok in enumerate(before_dd) if tok in ("-h", "--help")), default=None)
    if help_idx is None:
        return True
    prefix = before_dd[:help_idx]
    return not (
        prefix in ([], ["--runner", "slots"], ["--runner=slots"])
        or (prefix[:2] == ["--runner", "slots"] and len(prefix) == 3 and not prefix[2].startswith("-"))
        or (prefix[:1] == ["--runner=slots"] and len(prefix) == 2 and not prefix[1].startswith("-"))
    )


def parse_slots_args(argv: list[str]) -> str:
    """Validate the closed grammar `--runner slots [--] <alias>` or `--runner=slots [--] <alias>`."""
    argv = list(argv)
    if argv[:2] == ["--runner", "slots"]:
        rest = argv[2:]
    elif argv[:1] == ["--runner=slots"]:
        rest = argv[1:]
    else:
        raise ValueError(f"--runner slots reads {SLOTS_KEY} alone: use `--runner slots <alias>` with no other options")
    explicit_end = bool(rest and rest[0] == "--")
    if explicit_end:
        rest = rest[1:]
    if len(rest) != 1:
        raise ValueError(f"--runner slots reads {SLOTS_KEY}: expected one `<alias>`, got {len(rest)}")
    alias = rest[0]
    if not explicit_end and alias.startswith("-"):
        raise ValueError(f"--runner slots reads {SLOTS_KEY} alone: unexpected option {alias!r}")
    return alias


def upsert_slots(path: str, host: str, target_n: int, dry: bool = False) -> tuple[int, int, str]:
    """Raise `<host>:<n>` in wharf/linux-runner-slots to at least target_n (atomic write unless dry)."""
    lines: list[str] = []
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"{path} unreadable ({exc}); nothing written") from exc
    old, idx = None, -1
    for i, raw in enumerate(lines):
        s = raw.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        h, _, n = s.partition(":")
        if h.strip() == host and re.fullmatch(r"[0-9]+", n.strip()):
            old, idx = int(n.strip()), i
            break
    prev = old if old is not None else 1
    new_n = max(prev, target_n)
    if old is not None and new_n <= old:
        return prev, prev, f"{host}:{prev} already fits {target_n} in {path}"
    if dry:
        return prev, new_n, f"would raise {host} in {path} from {prev} to {new_n}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new_lines = list(lines)
    entry = f"{host}:{new_n}"
    if idx >= 0:
        new_lines[idx] = entry
    else:
        new_lines.append(entry)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(new_lines) + "\n")
    os.replace(tmp, path)
    return prev, new_n, f"set {host}:{new_n} in {path} (was {prev})"


def _pos_int(val: object) -> object:
    """Return positive non-bool integer `val`, else None."""
    return val if isinstance(val, int) and not isinstance(val, bool) and val > 0 else None


def r6_summary(phys_cpus: object, mem_bytes: object, units: int, mem_limit_str: str,
               installed_bytes: object = None, unit_cap: object = None) -> tuple[object, object]:
    """Return capacity and free units under R6 or an explicit unit ceiling; unread hardware returns unknown."""
    p_cpus = _pos_int(phys_cpus)
    m_bytes = _pos_int(mem_bytes)
    if p_cpus is None or m_bytes is None:
        return None, None
    unit_bytes = parse_mem_bytes(mem_limit_str)
    usable = max(0, m_bytes - RESERVE_BYTES)
    used = units * unit_bytes if installed_bytes is None else installed_bytes
    cap = max(0, min(p_cpus if unit_cap is None else unit_cap, units + (usable - used) // unit_bytes))
    return cap, max(0, cap - units)


def r6_check(host: str, target_units: int, phys_cpus: object, mem_bytes: object,
             mem_limit_str: str, existing_units: int = 0,
             installed_bytes: int = 0, unit_cap: object = None) -> tuple[object, object]:
    """Check physical cores (or an explicit unit ceiling), and installed plus proposed memory against RAM less 2 GB."""
    unit_bytes = parse_mem_bytes(mem_limit_str)
    return r6_fit(host, target_units, phys_cpus, mem_bytes, unit_bytes, existing_units=existing_units,
                  installed_bytes=installed_bytes, unit_label=mem_limit_str, unit_cap=unit_cap)


def r6_fit(host: str, target_units: int, phys_cpus: object, mem_bytes: object, unit_bytes: int,
           existing_units: int = 0, installed_bytes: int = 0, unit_label: str = "",
           unit_cap: object = None) -> tuple[object, object]:
    """R6's arithmetic, shared by `--runner add` and `--garm apply` (ci-solid S5): `(cap, None)` when
    target_units fit the physical cores (or a host's configured unit_cap, runner-host-limits) and, beside
    what is installed, RAM less 2 GB at unit_bytes a unit; `(cap, why)` when not; an unreadable core
    count or RAM refuses fail-closed."""
    p_cpus = _pos_int(phys_cpus)
    if p_cpus is None:
        return None, (
            f"R6 limit on {host}: physical CPU core count unreadable ({phys_cpus!r}); "
            "cannot verify R6 (refused fail-closed)"
        )
    m_bytes = _pos_int(mem_bytes)
    if m_bytes is None:
        return None, (
            f"R6 limit on {host}: RAM size unreadable ({mem_bytes!r}); "
            "cannot verify R6 (refused fail-closed)"
        )
    unit_bytes = max(1, unit_bytes)
    label = unit_label or format_gb(unit_bytes)
    usable = max(0, m_bytes - RESERVE_BYTES)
    max_ram = existing_units + (usable - installed_bytes) // unit_bytes
    ceiling = p_cpus if unit_cap is None else unit_cap
    cap = max(0, min(ceiling, max_ram))
    if unit_cap is not None and target_units > ceiling:
        return cap, (f"host runner limit on {host}: {target_units} runner units exceed its configured "
                     f"{ceiling} units (max {cap})")
    if unit_cap is None and target_units > p_cpus:
        return cap, (
            f"R6 limit on {host}: {target_units} runner units exceed its {p_cpus} physical core(s) "
            f"(max {cap}; count physical cores, not vCPUs)"
        )
    if target_units > max_ram:
        return cap, (
            f"R6 limit on {host}: {format_gb(installed_bytes)} installed + "
            f"{target_units - existing_units} × {label} exceeds RAM less 2 GB "
            f"({format_gb(m_bytes)} RAM, {format_gb(usable)} usable; max {cap})"
        )
    return cap, None


# Sent to a Linux host over ssh. Tests call collect() with only their own synthetic accounts.
HOST_INVENTORY_PY = r'''
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import sys

def directory(path):
    if path.is_symlink():
        raise ValueError("linked runner inventory directory: %s" % path)
    if path.exists():
        if not path.is_dir() or not os.access(path, os.R_OK | os.X_OK):
            raise ValueError("unreadable runner inventory directory: %s" % path)
        return True
    return False

def memory_bytes(path):
    if path.is_symlink():
        raise ValueError("linked runner unit: %s" % path)
    values = []
    for line in path.read_text().replace("\\\n", " ").splitlines():
        key, sep, value = line.strip().partition("=")
        if not sep:
            continue
        if key == "Memory":
            values.append(value.strip())
        elif key == "PodmanArgs":
            args = shlex.split(value)
            for i, arg in enumerate(args):
                if arg.startswith("--memory="):
                    values.append(arg.split("=", 1)[1])
                elif arg == "--memory" and i + 1 < len(args):
                    values.append(args[i + 1])
    caps = set()
    for value in values:
        match = re.fullmatch(r"([1-9][0-9]*)([kmgt]?)(?:i?b)?", value, re.I)
        if not match:
            raise ValueError("unreadable installed memory limit: %s" % path)
        caps.add(int(match[1]) * 1024 ** (" kmgt".index(match[2].lower()) if match[2] else 0))
    if not caps:
        return None   # a unit from before the caps (free CI S6): its reinstall writes one
    if len(caps) != 1:
        raise ValueError("conflicting installed memory limit: %s" % path)
    return caps.pop()

def registrations(base, depth=0):
    if not directory(base):
        return set()
    names = set()
    for child in base.iterdir():
        if child.name == ".dist":
            continue
        if child.is_symlink():
            raise ValueError("linked runner registration path: %s" % child)
        if child.name in (".runner", ".runner-pending"):
            # actions/runner writes .runner with a UTF-8 BOM (IOUtil.SaveObject, Encoding.UTF8)
            text = child.read_text(encoding="utf-8-sig")
            name = (json.loads(text).get("agentName") if child.name == ".runner"
                    else (text.splitlines()[1] if len(text.splitlines()) == 2 else None))
            if not isinstance(name, str) or not name:
                raise ValueError("unreadable runner registration: %s" % child)
            names.add(name)
        elif child.is_dir() and depth < 2:
            names.update(registrations(child, depth + 1))
    return names

def runner_evidence(home):
    """Whether a home holds anything of a runner, read without the strict checks: a system account's
    home (bin's /bin, a link on most hosts) is no runner home, yet a runner under a low UID still counts."""
    qdir = home / ".config" / "containers" / "systemd"
    try:
        reg = home / "actions-runners"
        if reg.exists() or reg.is_symlink():
            return True
        if qdir.is_dir():
            return any(p.name.startswith("ci-runner-") and p.name.endswith(".container") for p in qdir.iterdir())
        return qdir.is_symlink()
    except PermissionError:
        # unreadable here: the strict scan's refusal, which the sudo retry reads past
        raise ValueError("unreadable runner inventory directory: %s" % home)

def collect(accounts, current_uid, current_home, current_qdir, uid_min=1000):
    rows, seen = [], set()
    for uid, raw_home in accounts:
        if not raw_home or raw_home in ("/", "/nonexistent", "/dev/null"):
            continue
        # Any other account is scanned strictly only where its home holds a runner's files: a system
        # account's pseudo-home (bin's /bin, a link) or a person's linked dotfiles would refuse the whole
        # read, while a runner installed under any login must still count toward R6 (review round 3, items
        # 2 and 4; the landing review of 2026-12-06 widened it past UID_MIN). A linked home that resolves to
        # another account's home is that account's, counted there. Root and the explicitly selected login
        # are always scanned. uid_min is kept for callers; the rule no longer reads it.
        if uid not in (0, current_uid) and str(raw_home) != current_home:
            home = Path(raw_home)
            if home.is_symlink() and os.path.realpath(raw_home) in {
                    os.path.realpath(other) for other_uid, other in accounts
                    if other and (other_uid, other) != (uid, raw_home)}:
                continue
            if not runner_evidence(home):
                continue
        home = Path(raw_home)
        if not directory(home):
            continue
        identity = (uid, str(home))
        if identity in seen:
            continue
        seen.add(identity)
        qdir = (Path(current_qdir) if str(home) == current_home
                else home / ".config" / "containers" / "systemd")
        for path in (home / ".config", home / ".config" / "containers", qdir):
            directory(path)
        units = {}
        if directory(qdir):
            for path in qdir.iterdir():
                if not (path.name.startswith("ci-runner-") and path.name.endswith(".container")):
                    continue
                name = path.name[len("ci-runner-"):-len(".container")]
                units[name] = memory_bytes(path)
        reserved = registrations(home / "actions-runners")
        rows.extend({"uid": uid, "name": name, "memory": memory or 0, **({} if memory else {"uncapped": True})}
                    for name, memory in sorted(units.items()))
        rows.extend({"uid": uid, "name": name, "memory": 0, "reservation": True}
                    for name in sorted(reserved - units.keys()))
    return {"current_uid": current_uid, "runners": rows}

if __name__ == "__main__":
    try:
        uid, home, qdir = int(sys.argv[1]), sys.argv[2], sys.argv[3]
        accounts = [(p.pw_uid, p.pw_dir) for p in pwd.getpwall()]
        if not any(account_uid == 0 for account_uid, _ in accounts):
            raise ValueError("account registry unreadable or incomplete")
        if not any(raw_home == home for _, raw_home in accounts):
            accounts.append((uid, home))
        try:
            defs = Path("/etc/login.defs").read_text()
        except FileNotFoundError:
            defs = ""
        minimum = re.search(r"(?m)^\s*UID_MIN\s+([0-9]+)", defs)
        uid_min = int(minimum[1]) if minimum else 1000
        print("host_inventory " + json.dumps(collect(accounts, uid, home, qdir, uid_min)))
    except (OSError, ValueError, KeyError) as exc:
        print("aggregate runner inventory unreadable: %s" % exc, file=sys.stderr)
        sys.exit(2)
'''

# On an admin route the selected login is the runner login, with its own home and quadlet folder; the admin's
# home is read as any other account's (the landing review, 2026-12-06: its linked dotfiles refused every read).
HOST_INVENTORY_SH = (
    'if [ -n "${CI_INVENTORY_USER:-}" ]; then\n'
    '  uid=$(id -u "$CI_INVENTORY_USER") || exit 2\n'
    '  home=$(getent passwd "$CI_INVENTORY_USER" | cut -d: -f6)\n'
    '  [ -n "$home" ] || { echo "runner login $CI_INVENTORY_USER has no home" >&2; exit 2; }\n'
    '  qdir=$home/.config/containers/systemd\n'
    'else uid=$(id -u); home=$HOME; qdir=${XDG_CONFIG_HOME:-$HOME/.config}/containers/systemd; fi\n'
    'if out=$(python3 -c %s "$uid" "$home" "$qdir" 2>/dev/null); then\n'
    '  printf "%%s\\n" "$out"\n'
    'elif out=$(sudo -n python3 -c %s "$uid" "$home" "$qdir"); then\n'
    '  printf "%%s\\n" "$out"\n'
    'else echo "aggregate runner inventory unreadable across logins" >&2; exit 2; fi\n'
) % (shlex.quote(HOST_INVENTORY_PY), shlex.quote(HOST_INVENTORY_PY))


def host_inventory(info: dict, host: str) -> dict:
    """Validate a complete host inventory; missing installed limits never mean free capacity."""
    try:
        value = info.get("host_inventory")
        data = json.loads(value) if isinstance(value, str) else value
        if info.get("error") or not isinstance(data, dict):
            raise ValueError("no complete host inventory")
        rows = data.get("runners")
        if not isinstance(rows, list) or type(data.get("current_uid")) is not int:
            raise ValueError("incomplete host inventory")
        seen = set()
        for row in rows:
            if (not isinstance(row, dict) or type(row.get("uid")) is not int
                    or not isinstance(row.get("name"), str) or not row["name"]
                    or type(row.get("memory")) is not int or row["memory"] < 0
                    or (row["memory"] == 0 and row.get("reservation") is not True
                        and row.get("uncapped") is not True)):
                raise ValueError("incomplete runner memory inventory")
            identity = (row["uid"], row["name"].lower())
            if identity in seen:
                raise ValueError("duplicate host runner inventory entry")
            seen.add(identity)
        return data
    except (ValueError, TypeError) as exc:
        raise ValueError(f"R6 refused fail-closed: aggregate inventory on {host} unreadable: {exc}") from exc


def ssh_host_inventory(alias: str, runner_user: object = None) -> dict:
    """Read all logins' installed runner units and memory caps; retry only the read with sudo."""
    prefix = "CI_INVENTORY_USER=%s\n" % shlex.quote(runner_user) if runner_user else ""
    return host_inventory(_ssh_probe(alias, prefix + HOST_INVENTORY_SH, "ci-provider-host-inventory"), alias)


def inventory_routes(path: str) -> dict:
    """Read saved admin endpoints; a damaged map cannot silently discard parent limits."""
    try:
        with open(path, encoding="utf-8") as source:
            routes = json.load(source)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(f"runner inventory routes unreadable: {path}: {exc}") from exc
    if not isinstance(routes, dict):
        raise ValueError(f"runner inventory routes must be an object: {path}")
    for host, route in routes.items():
        if (not isinstance(host, str) or not SAFE_ALIAS_RE.fullmatch(host)
                or not isinstance(route, dict) or route.get("kind") not in ("linux", "lima")
                or not isinstance(route.get("host"), str) or not SAFE_ALIAS_RE.fullmatch(route["host"])
                or not isinstance(route.get("user", "ci"), str)
                or not SAFE_ALIAS_RE.fullmatch(route.get("user", "ci"))
                or ("parent" in route and (not isinstance(route["parent"], str)
                                           or not SAFE_ALIAS_RE.fullmatch(route["parent"])))
                or (route["kind"] == "lima" and
                    (not isinstance(route.get("limactl"), str) or not route["limactl"].startswith("/")
                     or any(c in route["limactl"] for c in "\r\n\0")))):
            raise ValueError(f"invalid runner inventory route for {host!r}: {path}")
    return routes


def save_inventory_route(path: str, host: str, route: dict) -> None:
    """Persist an admin route before installing runners, retaining it after a partial add."""
    routes = inventory_routes(path)
    routes[host] = route
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".runner-hosts-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(routes, output, indent=2, sort_keys=True)
            output.write("\n")
        inventory_routes(temporary)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_template_file(name: str) -> str:
    """Read a runner template file from modules/wharf/templates/runner/."""
    path = os.path.join(TEMPLATES_DIR, name)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def load_lima_template(ssh_port: int = 60022, cpus: int = 8, memory_gb: int = 32,
                       disk_gb: int = 80) -> dict[str, object]:
    """Load Lima VM template metadata and rendered YAML/--set parameters."""
    raw = read_template_file("lima-ci.yaml")
    meta: dict[str, str] = {}
    for line in raw.splitlines():
        m = re.match(r"^#\s*@(lima-[a-z0-9_-]+):\s*(.+?)\s*$", line)
        if m:
            meta[m.group(1)] = m.group(2)
    tag = meta.get("lima-tag", "")
    ver = tag[1:] if tag.startswith("v") else tag
    rendered = (raw.replace("@SSH_PORT@", str(ssh_port))
                   .replace("@CPUS@", str(cpus))
                   .replace("@MEMORY@", str(memory_gb))
                   .replace("@DISK@", str(disk_gb))
                   .replace("@TAG@", tag)
                   .replace("@VERSION@", ver))
    set_expr = (meta.get("lima-set", "")
                    .replace("@SSH_PORT@", str(ssh_port)))
    url_tpl = meta.get("lima-url-template", "").replace("@TAG@", tag).replace("@VERSION@", ver)
    sums_url = meta.get("lima-sha256sums-url", "").replace("@TAG@", tag).replace("@VERSION@", ver)
    return {
        "tag": tag,
        "version": ver,
        "base": meta.get("lima-base", "template://ubuntu-26.04"),
        "set": set_expr,
        "url_template": url_tpl,
        "sha256sums_url": sums_url,
        "sha256": {
            "arm64": meta.get("lima-sha256-darwin-arm64", ""),
            "x86_64": meta.get("lima-sha256-darwin-x86_64", ""),
        },
        "yaml": rendered,
    }


_GUEST_PROBE_SH = r"""
gp=$(lscpu -p=CORE,SOCKET 2>/dev/null | grep -E '^[0-9]+,' | sort -u | wc -l | tr -d ' ' || true)
case "$gp" in ""|0)
  cps=$(lscpu 2>/dev/null | awk -F: '/^Core\(s\) per socket:/ {gsub(/[^0-9]/,"",$2); print $2; exit}' || true)
  socks=$(lscpu 2>/dev/null | awk -F: '/^Socket\(s\):/ {gsub(/[^0-9]/,"",$2); print $2; exit}' || true)
  if [ -n "$cps" ] && [ -n "$socks" ] && [ "$cps" -gt 0 ] 2>/dev/null && [ "$socks" -gt 0 ] 2>/dev/null; then
    gp=$((cps * socks))
  else
    gp=0
  fi
  ;;
esac
echo "guest_phys_cpus ${gp:-0}"
gm=$(free -b 2>/dev/null | awk '/^Mem:/ {print $2; exit}' || true)
[ -n "$gm" ] || gm=$(awk '/^MemTotal:/ {print $2 * 1024; exit}' /proc/meminfo 2>/dev/null || true)
[ -n "$gm" ] && echo "guest_mem_bytes $gm"
_guest_units_dir() {
  b=$1
  for d in "$b/.config" "$b/.config/containers" "$b/.config/containers/systemd" "$b/actions-runners"; do
    [ ! -L "$d" ] || return 1
    if [ -e "$d" ] || [ -L "$d" ]; then
      [ -d "$d" ] && [ -r "$d" ] && [ -x "$d" ] || return 1
    fi
  done
  if [ -d "$b/.config/containers/systemd" ]; then
    paths=$(find "$b/.config/containers/systemd" -maxdepth 1 -name 'ci-runner-*.container' 2>/dev/null) || return 1
    printf '%s\n' "$paths" | sed '/^$/d; s,.*/ci-runner-,,; s,\.container$,,'
  fi
  paths=""
  if [ -d "$b/actions-runners" ]; then
    links=$(find "$b/actions-runners" -mindepth 1 -maxdepth 2 -type l -print -quit 2>/dev/null) || return 1
    [ -z "$links" ] || return 1
    paths=$(find "$b/actions-runners" -mindepth 2 -maxdepth 3 \( -name .runner -o -name .runner-pending \) 2>/dev/null) || return 1
  fi
  while IFS= read -r rf; do
    [ -n "$rf" ] || continue
    [ -r "$rf" ] || return 1
    an=""
    case "$rf" in
      (*/.runner) an=$(grep -o '"agentName":[[:space:]]*"[^"]*"' "$rf" 2>/dev/null | head -n1 | sed 's/.*"agentName":[[:space:]]*"//; s/"$//' || true) ;;
      (*/.runner-pending) an=$(sed -n 2p "$rf" 2>/dev/null || true) ;;
    esac
    printf '%s\n' "${an:-dir:${rf%/*}}"
  done <<< "$paths"
}
if id ci >/dev/null 2>&1; then
  if [ "$(id -u)" = "$(id -u ci)" ]; then echo "guest_login_is_ci 1"
  else echo "guest_login_is_ci 0"; fi
  if [ ! -d /home/ci ]; then
    echo "guest_units_unread 1"
  elif [ -r /home/ci ] && [ -x /home/ci ]; then
    if gu=$(_guest_units_dir /home/ci); then
      echo "guest_units $(printf '%s\n' "$gu" | sort -u | grep -c . || true)"
    else echo "guest_units_unread 1"; fi
  elif sudo -n test -r /home/ci 2>/dev/null; then
    if gu=$(sudo -n bash -c "$(declare -f _guest_units_dir); _guest_units_dir /home/ci"); then
      echo "guest_units $(printf '%s\n' "$gu" | sort -u | grep -c . || true)"
    else echo "guest_units_unread 1"; fi
  else
    echo "guest_units_unread 1"
  fi
else
  echo "guest_login_is_ci 0"
  echo "guest_units 0"
fi
""".strip()

_MAC_PROBE_SH = r'''set -euo pipefail
echo "system $(uname -s)"
echo "arch $(uname -m)"
echo "phys_cpus $(sysctl -n hw.physicalcpu 2>/dev/null || echo 0)"
echo "mem_bytes $(sysctl -n hw.memsize 2>/dev/null || echo 0)"
echo "owner $(id -un)"
lc=""
for cand in "$HOME/.local/bin/limactl" "$HOME/.local/lima/bin/limactl"; do
  if [ -x "$cand" ]; then lc=$cand; break; fi
done
if [ -z "$lc" ]; then lc=$(command -v limactl 2>/dev/null || true); fi
if [ -n "$lc" ]; then
  echo "limactl $lc"
  digest=$(shasum -a 256 "$lc" 2>/dev/null | awk '{print $1}' || true)
  [ -z "$digest" ] || echo "limactl_sha256 $digest"
  vstat=$("$lc" list --format '{{.Name}}:{{.Status}}' 2>/dev/null | awk -F: '$1=="ci"{print $2; exit}' || true)
  if [ -n "$vstat" ]; then
    echo "vm_status $vstat"
    vport=$("$lc" list --format '{{.Name}}:{{.SSHLocalPort}}' 2>/dev/null | awk -F: '$1=="ci" && $2 ~ /^[0-9]+$/ {print $2; exit}' || true)
    [ -n "$vport" ] || vport=$(awk '/^[[:space:]]*localPort:[[:space:]]*[0-9]+/{gsub(/[^0-9]/,"",$0); print; exit}' "$HOME/.lima/ci/lima.yaml" 2>/dev/null || true)
    [ -n "$vport" ] && echo "vm_ssh_port $vport"
    vcpus=$(awk '/^cpus:[[:space:]]*[0-9]+/{print $2; exit}' "$HOME/.lima/ci/lima.yaml" 2>/dev/null || true)
    vmem=$(awk '/^memory:[[:space:]]*"?[0-9]+GiB"?/{gsub(/[^0-9]/,"",$2); print $2; exit}' "$HOME/.lima/ci/lima.yaml" 2>/dev/null || true)
    [ -n "$vcpus" ] && echo "vm_cpus $vcpus"
    [ -n "$vmem" ] && echo "vm_mem_gb $vmem"
    if [ "$vstat" = Running ]; then
      "$lc" shell ci bash -c @GUEST_PROBE@ </dev/null 2>/dev/null || true
      "$lc" shell ci bash -c @HOST_INVENTORY@ ci-provider-host-inventory </dev/null 2>/dev/null || true
    fi
  fi
fi
'''.replace("@GUEST_PROBE@", shlex.quote(_GUEST_PROBE_SH)).replace("@HOST_INVENTORY@", shlex.quote(HOST_INVENTORY_SH))


def _ssh_probe(alias: str, script: str, label: str) -> dict[str, object]:
    """Read a host probe's tagged values over ssh, without forwarding the caller's stdin."""
    remote = f"bash -c {shlex.quote(script)} {label}"
    try:
        r = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", alias, remote],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": str(exc)}
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip()[:200]
        return {"error": f"ssh {alias} exited {r.returncode}: {err or 'no output'}"}
    int_keys = {"phys_cpus", "mem_bytes", "vm_ssh_port", "vm_cpus", "vm_mem_gb",
                "guest_phys_cpus", "guest_mem_bytes", "guest_units", "guest_units_unread", "guest_login_is_ci"}
    info: dict[str, object] = {}
    for line in r.stdout.splitlines():
        k, _, v = line.partition(" ")
        if k in int_keys and v.strip().isdigit():
            info[k] = int(v.strip())
        elif k and v:
            info[k] = v.strip()
    return info


def ssh_probe_mac(alias: str) -> dict[str, object]:
    """Probe target Mac for physical hardware, owner, and limactl/VM state."""
    return _ssh_probe(alias, _MAC_PROBE_SH, "ci-provider-mac-probe")


def ssh_probe_guest(alias: str) -> dict[str, object]:
    """Count the ci login's runners through the provisioning login before any writes."""
    return _ssh_probe(alias, "set -euo pipefail\n" + _GUEST_PROBE_SH, "ci-provider-guest-probe")


def ssh_lima_inventory(alias: str, limactl: object = None, runner_user: object = None) -> dict:
    """Read guest-wide capacity through the Mac's Lima admin login, without Mac sudo."""
    select = (f"limactl={shlex.quote(limactl)}\n" if isinstance(limactl, str) and limactl
              else 'limactl="$HOME/.local/lima/bin/limactl"\n')
    prefix = "CI_INVENTORY_USER=%s\n" % shlex.quote(runner_user) if runner_user else ""
    script = select + '"$limactl" shell ci bash -c %s ci-provider-host-inventory\n' % shlex.quote(prefix + HOST_INVENTORY_SH)
    return host_inventory(_ssh_probe(alias, script, "ci-provider-lima-inventory"), alias)


_PARENT_PROBE_SH = r'''set -eu
sys=$(uname -s)
echo "system $sys"
if [ "$sys" = Darwin ]; then
  echo "phys_cpus $(sysctl -n hw.physicalcpu)"
  echo "mem_bytes $(sysctl -n hw.memsize)"
else
  pc=$(lscpu -p=Core,Socket 2>/dev/null | grep -v '^#' | sort -u | wc -l | tr -d ' ')
  echo "phys_cpus ${pc:-0}"
  awk '/^MemTotal:/ {print "mem_bytes " $2 * 1024; exit}' /proc/meminfo
fi
'''


def ssh_parent_hardware(alias: str) -> dict:
    """Read a guest's parent host's physical capacity (a Mac, or a Linux host running Lima) without
    probing or changing its VM."""
    return _ssh_probe(alias, _PARENT_PROBE_SH, "ci-provider-parent-probe")


def ssh_login_name(alias: str) -> object:
    """The login an ssh alias reaches, read from the host (`id -un`); None when unread."""
    name = _ssh_probe(alias, 'echo "login $(id -un)"\n', "ci-provider-login-probe").get("login")
    return name if isinstance(name, str) and SAFE_ALIAS_RE.fullmatch(name) else None


def ssh_machine_id(alias: str) -> object:
    """The machine an ssh alias reaches (`/etc/machine-id`); None when unread."""
    mid = _ssh_probe(alias, 'echo "machine_id $(cat /etc/machine-id)"\n', "ci-provider-machine-probe").get("machine_id")
    return mid if isinstance(mid, str) and re.fullmatch(r"[0-9a-f]{32}", mid) else None


def guest_units(info: dict[str, object], host: str) -> int:
    """Require an explicit runner count; an incomplete probe is no proof of free room."""
    units = info.get("guest_units")
    if info.get("error") or info.get("guest_units_unread") or not isinstance(units, int) or units < 0:
        raise ValueError(f"runner units for ci on {host} are unreadable; R6 refused fail-closed")
    return units


def read_local_pubkey_info() -> tuple[str, object]:
    """Return `(pubkey_line, private_key_path_or_None)` for the installing Mac's SSH public key."""
    env_path = os.environ.get("REGATTA_CI_SSH_KEY")
    ssh_dir = os.path.join(os.path.expanduser("~"), ".ssh")
    candidates = [env_path] if env_path else [
        os.path.join(ssh_dir, "id_ed25519.pub"),
        os.path.join(ssh_dir, "id_ecdsa.pub"),
        os.path.join(ssh_dir, "id_rsa.pub"),
    ]
    if not env_path and os.path.isdir(ssh_dir):
        for name in sorted(os.listdir(ssh_dir)):
            if name.endswith(".pub"):
                p = os.path.join(ssh_dir, name)
                if p not in candidates:
                    candidates.append(p)
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and PUBKEY_LINE_RE.match(line):
                    priv = path[:-4] if path.endswith(".pub") else None
                    priv_out = priv if (priv and os.path.isfile(priv)) else None
                    return line, priv_out
    raise ValueError(
        "no SSH public key found (checked REGATTA_CI_SSH_KEY and id_ed25519/ecdsa/rsa .pub under .ssh)"
    )


def read_local_pubkey() -> str:
    """Read the installing Mac's single-line SSH public key."""
    pub, _ = read_local_pubkey_info()
    return pub


def ssh_config_path() -> str:
    """Return path to the installing Mac's ssh config file."""
    override = os.environ.get("REGATTA_SSH_CONFIG")
    return override if override else os.path.join(os.path.expanduser("~"), ".ssh", "config")


def _is_default_identity(val: str) -> bool:
    """True when `identityfile` path is OpenSSH's built-in default `~/.ssh/id_*`."""
    norm = val.strip()
    if os.path.basename(norm) not in DEFAULT_IDENTITY_NAMES:
        return False
    home_ssh = os.path.normpath(os.path.expanduser("~/.ssh"))
    parent = os.path.normpath(os.path.dirname(os.path.expanduser(norm)))
    return norm.startswith("~/.ssh/") or parent == home_ssh


def resolve_ssh_endpoint(alias: str) -> dict[str, object]:
    """Read HostName, Port, ProxyJump, and non-default IdentityFiles via `ssh -G`."""
    out: dict[str, object] = {"hostname": alias, "port": None, "proxy_jump": None, "identity_files": []}
    try:
        r = subprocess.run(
            ["ssh", "-G", alias],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return out
    if r.returncode != 0:
        return out
    seen_ids: set[str] = set()
    id_files: list[str] = []
    for line in r.stdout.splitlines():
        k, _, v = line.strip().partition(" ")
        v = v.strip()
        if k == "hostname" and v:
            out["hostname"] = v
        elif k == "port" and v.isdigit() and int(v) != 22:
            out["port"] = int(v)
        elif k == "proxyjump" and v and v.lower() != "none":
            out["proxy_jump"] = v
        elif k == "identityfile" and v and v.lower() != "none" and not _is_default_identity(v):
            if v not in seen_ids:
                seen_ids.add(v)
                id_files.append(v)
    out["identity_files"] = id_files
    return out


def parse_ssh_alias_block(alias: str) -> object:
    """Return parsed Host `<alias>` stanza from ssh_config_path() or None if absent."""
    cfg = ssh_config_path()
    if not os.path.isfile(cfg):
        return None
    with open(cfg, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    in_block = False
    found: object = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m_host = re.match(r"^Host\s+(.+)$", stripped, re.I)
        if m_host:
            in_block = alias in m_host.group(1).split()
            if in_block and found is None:
                found = {"hostname": None, "user": None, "port": None, "proxy_jump": None}
            continue
        if re.match(r"^Match\b", stripped, re.I):
            in_block = False
            continue
        if in_block and isinstance(found, dict):
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                k, v = parts[0].lower(), parts[1].strip()
                if k in ("hostname", "user", "proxyjump"):
                    found["proxy_jump" if k == "proxyjump" else k] = v
                elif k == "port" and v.isdigit():
                    found["port"] = int(v)
    return found


def ssh_alias_conflict(alias: str, hostname: str, port: object = None, proxy_jump: object = None,
                       user: str = "ci") -> object:
    """Return conflict description if Host `<alias>` exists with different settings, else None."""
    block = parse_ssh_alias_block(alias)
    if not isinstance(block, dict):
        return None
    want_port = port if isinstance(port, int) and port > 0 else 22
    have_port = block["port"] if isinstance(block["port"], int) else 22
    if have_port != want_port:
        return f"ssh alias {alias} already configured with Port {have_port}, conflicts with Port {want_port}"
    if block["user"] and block["user"] != user:
        return f"ssh alias {alias} already configured with User {block['user']!r}, expected {user!r}"
    if block["hostname"] and block["hostname"] != hostname:
        return f"ssh alias {alias} already configured with HostName {block['hostname']!r}, expected {hostname!r}"
    want_pj = proxy_jump if isinstance(proxy_jump, str) and proxy_jump.lower() not in ("", "none") else None
    have_pj = block["proxy_jump"] if isinstance(block["proxy_jump"], str) and block["proxy_jump"].lower() not in ("", "none") else None
    if want_pj != have_pj:
        return f"ssh alias {alias} already configured with ProxyJump {have_pj!r}, expected {want_pj!r}"
    return None


def _check_ssh_alias(alias: str, cfg: str, hostname: str, user: str,
                     port: object, proxy_jump: object) -> list[str]:
    """Ask OpenSSH to verify the effective connection settings without connecting."""
    try:
        result = subprocess.run(
            ["ssh", "-G", "-F", cfg, alias], stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"ssh -G could not validate alias {alias}: {exc}")
    if result.returncode:
        raise ValueError(f"ssh -G could not validate alias {alias} (exit {result.returncode})")
    effective = dict(line.split(None, 1) for line in result.stdout.splitlines() if len(line.split(None, 1)) == 2)
    wanted = {"hostname": hostname, "user": user, "port": str(port or 22), "proxyjump": proxy_jump or "none"}
    for key, value in wanted.items():
        actual = effective.get(key, "none" if key == "proxyjump" else "")
        if actual != value:
            raise ValueError(f"ssh alias {alias}: effective {key} is {actual!r}, expected {value!r}")
    return [line.split(None, 1)[1] for line in result.stdout.splitlines() if line.startswith("identityfile ")]


def ensure_ssh_alias(alias: str, hostname: str, port: object = None, proxy_jump: object = None,
                     user: str = "ci", dry: bool = False, identity_files: object = (),
                     host_key_alias: object = None) -> tuple[bool, str]:
    """Ensure Host `<alias>` exists in the installing Mac's ssh config (0600)."""
    cfg = ssh_config_path()
    conflict = ssh_alias_conflict(alias, hostname, port=port, proxy_jump=proxy_jump, user=user)
    if conflict:
        raise ValueError(f"{conflict} ({cfg})")
    existing = ""
    if os.path.isfile(cfg):
        with open(cfg, encoding="utf-8") as fh:
            existing = fh.read()
    pat = re.compile(r"^\s*Host\s+(?:.*\s+)?" + re.escape(alias) + r"(?:\s|$)", re.M)
    if pat.search(existing):
        have = _check_ssh_alias(alias, cfg, hostname, user, port, proxy_jump)
        normalized = {os.path.normpath(os.path.expanduser(path)) for path in have}
        wanted = identity_files if isinstance(identity_files, (list, tuple)) else ()
        if all(os.path.normpath(os.path.expanduser(path)) in normalized for path in wanted if isinstance(path, str) and path):
            return False, f"ssh alias {alias} already configured in {cfg}"
    block = [f"Host {alias}", f"    HostName {hostname}", f"    User {user}",
             f"    Port {port or 22}", f"    ProxyJump {proxy_jump or 'none'}"]
    if isinstance(host_key_alias, str) and host_key_alias:
        block.append(f"    HostKeyAlias {host_key_alias}")
    if isinstance(identity_files, (list, tuple)):
        for idf in identity_files:
            if isinstance(idf, str) and idf:
                block.append(f"    IdentityFile {idf}")
    snippet = "\n".join(block) + "\n"
    if dry:
        return True, f"would write ssh alias {alias} ({user}@{hostname}) to {cfg}"
    os.makedirs(os.path.dirname(cfg), mode=0o700, exist_ok=True)
    # OpenSSH keeps the first value. Reset to Host * so original global defaults still apply to other hosts.
    new_text = snippet + ("\nHost *\n" + existing if existing.strip() else "")
    # the checked candidate replaces the config whole (a linked config's target, so the link stays): a failed
    # or interrupted write leaves the old config, never an empty one (the landing review, 2026-12-06)
    target = os.path.realpath(cfg)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(target),
                                     delete=False) as candidate:
        candidate.write(new_text)
    replaced = False
    try:
        os.chmod(candidate.name, 0o600)
        _check_ssh_alias(alias, candidate.name, hostname, user, port, proxy_jump)
        os.replace(candidate.name, target)
        replaced = True
    finally:
        if not replaced and os.path.lexists(candidate.name):
            os.unlink(candidate.name)
    return True, f"wrote ssh alias {alias} ({user}@{hostname}) to {cfg}"


def ensure_known_hosts(host_key_alias: str, hostkey_lines: list[str], dry: bool = False) -> int:
    """Record guest SSH host public keys under `host_key_alias` in known_hosts beside ssh_config_path()."""
    cleaned: list[str] = []
    for raw in hostkey_lines:
        parts = raw.strip().split()
        if len(parts) >= 2 and PUBKEY_LINE_RE.match(" ".join(parts[:2])):
            cleaned.append(f"{host_key_alias} {parts[0]} {parts[1]}")
    if not cleaned:
        return 0
    kh = os.path.join(os.path.dirname(ssh_config_path()), "known_hosts")
    existing = set()
    if os.path.isfile(kh):
        with open(kh, encoding="utf-8") as fh:
            existing = {ln.strip() for ln in fh if ln.strip()}
    missing = [entry for entry in dict.fromkeys(cleaned) if entry not in existing]
    if not missing or dry:
        return len(missing)
    os.makedirs(os.path.dirname(kh), mode=0o700, exist_ok=True)
    fd = os.open(kh, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        for entry in missing:
            fh.write(entry + "\n")
    os.chmod(kh, 0o600)
    return len(missing)


def remote_lima_install_script(arch: str, tpl: dict[str, object], found_limactl: object,
                               balloon_sha256: object = None) -> str:
    """Build target Mac shell snippet to use existing/balloon limactl or install pinned Lima."""
    sha_map = tpl.get("sha256")
    expected_sha = sha_map.get(arch, "") if isinstance(sha_map, dict) else ""
    if not expected_sha:
        raise ValueError(f"no pinned Lima SHA-256 for Darwin arch {arch!r}")
    lima_arch = "arm64" if arch == "arm64" else "x86_64"
    url = str(tpl["url_template"]).replace("@ARCH@", lima_arch)
    sums_url = str(tpl["sha256sums_url"])
    tgz_name = url.rsplit("/", 1)[-1]
    script = "\n".join([
        'LIMA_DIR="$HOME/.local/lima"',
        'archive="$LIMA_DIR/.ci-provider-release.tar.gz"',
        'digest() { shasum -a 256 "$1" | awk \'{print $1}\'; }',
        f'pinned={shlex.quote(expected_sha)}',
        'if [ ! -f "$archive" ] || [ "$(digest "$archive")" != "$pinned" ]; then',
        '  tmp=$(mktemp -d)',
        '  trap \'rm -rf "$tmp"\' EXIT',
        f'  curl -fsSL --retry 2 -o "$tmp/SHA256SUMS" {shlex.quote(sums_url)} </dev/null',
        f'  curl -fsSL --retry 2 -o "$tmp/{tgz_name}" {shlex.quote(url)} </dev/null',
        '  got=$( (shasum -a 256 "$tmp/' + tgz_name + '" 2>/dev/null || sha256sum "$tmp/' + tgz_name + '") | awk \'{print $1}\')',
        '  if [ "$got" != "$pinned" ]; then',
        '    echo "Lima tarball SHA-256 mismatch: got $got expected $pinned" >&2; exit 3',
        '  fi',
        f'  sum_line=$(awk -v f={shlex.quote(tgz_name)} \'{{n=$2; sub(/^\\*?(\\.\\/)?/, "", n); if (n == f) {{print $1; exit}}}}\' "$tmp/SHA256SUMS")',
        '  if [ "$sum_line" != "$pinned" ]; then',
        '    echo "Lima SHA256SUMS mismatch for archive: got $sum_line expected $pinned" >&2; exit 3',
        '  fi',
        '  mkdir -p "$LIMA_DIR"',
        f'  cp "$tmp/{tgz_name}" "$archive"',
        'fi',
        'entry=$(tar -tzf "$archive" | awk \'$0 == "bin/limactl" || $0 == "./bin/limactl" {print}\')',
        '[ -n "$entry" ] || { echo "Lima archive lacked bin/limactl" >&2; exit 3; }',
        'expected=$(tar -xOzf "$archive" "$entry" | shasum -a 256 | awk \'{print $1}\')',
        'if [ ! -x "$LIMA_DIR/bin/limactl" ] || [ "$(digest "$LIMA_DIR/bin/limactl")" != "$expected" ]; then',
        '  tar -xzf "$archive" -C "$LIMA_DIR" </dev/null',
        'fi',
        '[ "$(digest "$LIMA_DIR/bin/limactl")" = "$expected" ] || { echo "Lima installed binary mismatch" >&2; exit 3; }',
        'limactl="$LIMA_DIR/bin/limactl"',
    ]) + "\n"
    if (isinstance(balloon_sha256, str) and re.fullmatch(r"[a-fA-F0-9]{64}", balloon_sha256)
            and isinstance(found_limactl, str) and found_limactl):
        return (f'if [ "$(shasum -a 256 {shlex.quote(found_limactl)} | awk \'{{print $1}}\')" = '
                f'{shlex.quote(balloon_sha256.lower())} ]; then\n'
                f'limactl={shlex.quote(found_limactl)}\nelse\n' + script + 'fi\n')
    return script


def remote_lima_create_script(tpl: dict[str, object], cpus: int, mem_gb: int, disk_gb: int = 80,
                              vm_name: str = "ci", vm_status: object = None) -> str:
    """Build target Mac shell snippet to create/start the shared Lima VM without sudo."""
    base = shlex.quote(str(tpl["base"]))
    set_expr = shlex.quote(str(tpl["set"]))
    lines: list[str] = []
    if vm_status == "Running":
        lines.append(f'echo "Lima VM {vm_name} already running"')
    elif vm_status:
        lines.append(f'"$limactl" start --tty=false {shlex.quote(vm_name)} </dev/null')
    else:
        lines.append(
            f'"$limactl" create --name={shlex.quote(vm_name)} --tty=false {base} '
            f'--vm-type=vz --cpus={int(cpus)} --memory={int(mem_gb)} --disk={int(disk_gb)} '
            f'--set {set_expr} </dev/null'
        )
        lines.append(f'"$limactl" start --tty=false {shlex.quote(vm_name)} </dev/null')
    return "\n".join(lines) + "\n"


PROVISION_TIMEOUT = 1800


def provision_via_ssh(host: str, shell_cmd: str, nft_text: str) -> tuple[int, str, str]:
    """Run guest provisioning script over ssh with cifence.nft fed on stdin."""
    try:
        r = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", host, shell_cmd],
            input=nft_text, text=True, capture_output=True, timeout=PROVISION_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        # a first `--new mac` fetches Lima and an image, boots and apt-installs: minutes, on a slow link more
        return 124, "", ("provisioning ran past %d s and was cut; the host may hold a half-done install: run "
                         "`sudo dpkg --configure -a` there, then this command again" % PROVISION_TIMEOUT)
    return r.returncode, r.stdout or "", r.stderr or ""


def parse_add_args(argv: list[str], positionals: list[str], new_kind: object) -> tuple[str, object, object]:
    """Resolve `(repo_arg, count, new_alias)` for all `--runner add` positional placements."""
    value_flags = {"--to", "--limit", "--key", "--value", "--receipt", "--expected-raw",
                   "--runner", "--overflow", "--context", "--runs-on-var", "--host",
                   "--labels", "--name", "--instance", "--usage", "--new", "--ssh-port",
                   "--parent", "--admin"}
    pre_repo: list[str] = []
    after: list[str] = []
    new_alias: object = None
    seen_runner, in_opts = False, True
    i = 0
    while i < len(argv):
        tok = argv[i]
        if in_opts and tok == "--":
            in_opts = False
        elif in_opts and (tok == "--runner" or tok.startswith("--runner=")):
            seen_runner = True
            i += 0 if "=" in tok else 1
        elif in_opts and (tok == "--new" or tok.startswith("--new=")):
            i += 0 if "=" in tok else 1
            if i + 1 < len(argv) and not argv[i + 1].startswith("-") and not re.fullmatch(r"-?[0-9]+", argv[i + 1]):
                if new_kind and new_alias is None:
                    new_alias = argv[i + 1]
                    i += 1
        elif in_opts and tok.split("=", 1)[0] in value_flags:
            i += 0 if "=" in tok else 1
        elif in_opts and seen_runner and re.fullmatch(r"-[0-9]+", tok):
            after.append(tok)   # `add -2` is a count the check below refuses, not an option to skip
        elif in_opts and tok.startswith("-"):
            pass
        else:
            (after if seen_runner else pre_repo).append(tok)
        i += 1
    if not argv and positionals:
        pre_repo = list(positionals[:1])
        after = list(positionals[1:])
    if len(pre_repo) > 1:
        raise ValueError(f"unexpected extra argument {pre_repo[1]!r} for --runner add")
    repo_arg = pre_repo[0] if pre_repo else "."
    count: object = None
    for tok in after:
        if re.fullmatch(r"-?[0-9]+", tok):
            if count is not None:
                raise ValueError(f"two runner counts given ({count}, {tok})")
            n = int(tok)
            if n < 1:
                raise ValueError(f"--runner add count must be 1 or more (got {n})")
            count = n
        elif new_kind and new_alias is None:
            new_alias = tok
        else:
            raise ValueError(f"unexpected argument {tok!r} for --runner add")
    return repo_arg, count, new_alias
