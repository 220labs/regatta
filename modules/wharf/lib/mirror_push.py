"""The transcript mirror's send: one judged stage to one receiver, in three calls (mirror-push-split S26, R19-R21).

`open` asks the far side who it is and makes its two folders, `rsync` sends the stage, `stamp` writes `<me>.at`. A
receiver that fails any of the three is named with the call and its exit code, and keeps its old stamp to age; rsync's own
words are never repeated, as they can hold a session id or a folder (R7). `keep_list` is what the receiver's `--delete`
leaves alone: the sessions that did not read this hour and the logins that did not stand.
Rule: docs/mirror-push-split-2026-12-25/part3-rules.md, section 5. `tend` runs the calls (its `capped`). Python 3.9, stdlib only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shlex
from typing import Callable, Iterable, NamedTuple, Optional

SSH = "ssh -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes"
CALL_CAP = 60.0   # seconds for `open` and `stamp`, whose work is a few lstats; the send has tend's own cap
NAME_LINE = "regatta-mirror name="
LABEL_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\Z")   # a host's label, as common.host_name() spells one

# What the far side runs, by `sh -c`, in the login's home: VERB PATH ME BERTH TIME [open scope...]. PATH ends
# wharf/transcripts (tend's _parse_push_path), so the config dir is the folder above wharf. It names itself as
# common.host_name() does, and nothing is made before that name is the line's berth: an alias that moved must not put
# one owner's folder on another host. Its own node's scope is judged here, as this host alone knows whose node it is (S24's
# carry): any scope the sender does not list as open refuses, an unread one too. Both verbs make every check again.
FAR = r"""umask 077
verb=$1 dir=$2 me=$3 berth=$4 at=$5
shift 5
wharf=${dir%/transcripts}
config=${wharf%wharf}
config=${config:-./}
first() { LC_ALL=C sed -n "s/^[[:space:]]*//;s/[[:space:]]*\$//;/./{p;q;}" "$1" 2>/dev/null; }
label() { printf %s "$1" | LC_ALL=C tr A-Z a-z | LC_ALL=C tr -c a-z0-9- - | sed "s/^-*//;s/-*\$//"; }
name=$(label "$(first "${config}wharf-runs/host")")
if [ -z "$name" ]; then
  raw=$(scutil --get LocalHostName 2>/dev/null)
  [ -n "$raw" ] || raw=$(uname -n | sed "s/[.].*//")
  name=$(label "$raw")
fi
printf "regatta-mirror name=%s\n" "${name:-host}"
[ "${name:-host}" = "$berth" ] || exit 21
node=${config}wharf-runs/node/scope
if [ -e "$node" ] || [ -L "$node" ]; then
  [ -f "$node" ] && [ -r "$node" ] || exit 22
  scope=$(first "$node")
  told=
  for open in "" "$@"; do [ "$scope" = "$open" ] && told=1; done
  [ -n "$told" ] || exit 22
fi
for p in "$wharf" "$dir" "$dir/$me" "$dir/$me.at"; do [ -L "$p" ] && exit 24; done
[ -d "$wharf" ] || exit 23
command -v rsync >/dev/null 2>&1 || exit 25
case $verb in
open)
  for p in "$dir" "$dir/$me"; do [ -d "$p" ] || mkdir "$p" 2>/dev/null || [ -d "$p" ] || exit 26; done ;;
stamp)
  [ -d "$dir/$me" ] && [ ! -d "$dir/$me.at" ] || exit 27
  tmp=$(mktemp "$dir/.$me.at.XXXXXX" 2>/dev/null) || exit 27
  printf "%s\n" "$at" > "$tmp" && mv -f "$tmp" "$dir/$me.at" || { rm -f "$tmp"; exit 27; } ;;
*) exit 2 ;;
esac"""
FAR_SAYS = {
    21: "another host answers there",
    22: "its node belongs to a scope not told open here",
    23: "no wharf folder there",
    24: "a link stands in the way there",
    25: "no rsync there",
    26: "its folders cannot be made",
    27: "its stamp cannot be written",
}


@dataclass
class Handover:
    """What the judge of one round hands the send, beside the stage."""
    clock: float = 0.0                                  # read before the first folder was listed: the stamp's time
    held_ids: set[str] = field(default_factory=set)
    withdrawn_ids: set[str] = field(default_factory=set)
    held_logins: list[str] = field(default_factory=list)   # stage folder names (`.claude*`) of logins that did not stand
    staged_bytes: int = 0
    lock: int = -1   # the stage lock's descriptor: the send's rsync holds it too


class Calls(NamedTuple):
    """One receiver's three command lines, in order."""
    open: list[str]
    send: list[str]
    stamp: list[str]


Runner = Callable[[list[str], Optional[float]], "tuple[int, str]"]   # (command, cap or None for the send's) -> (exit, output)


def _plain_id(sid: str, odd: str) -> str:
    """SID as an rsync pattern: each byte outside [A-Za-z0-9._-] is ODD, a run of `*` one (`**` would cross a folder)."""
    out = "".join(c if re.fullmatch(r"[A-Za-z0-9._-]", c) else odd * len(os.fsencode(c)) for c in sid)
    return re.sub(r"\*+", "*", out)


def keep_list(hand: Handover) -> str:
    """The `--exclude-from` file: first match wins, and what is excluded `--delete` leaves at the receiver.

    A held id's odd character keeps more (`*`), a withdrawn one's removes more (`?` a byte). A withdrawn id goes first,
    as `+`, where a later line could keep its copy: one in a held login, or one a `*` of a held id takes."""
    held = sorted({_plain_id(s, "*") for s in hand.held_ids})
    lines = []
    if hand.held_logins or any("*" in s for s in held):
        lines += [f"+ /.claude*/projects/*/{s}.jsonl" for s in sorted({_plain_id(s, "?") for s in hand.withdrawn_ids})]
    lines += [f"/.claude*/projects/*/{s}.jsonl" for s in held]
    lines += [f"/{login}/projects/*/*.jsonl" for login in sorted(set(hand.held_logins))]
    return "".join(line + "\n" for line in lines)


def write_keep(path: Path, hand: Handover) -> None:
    with open(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "w", encoding="ascii") as f:
        f.write(keep_list(hand))


def prune_empty(stage: Path) -> None:
    """Remove the folders a withdrawal emptied, so the send needs no --prune-empty-dirs."""
    for folder, _, _ in os.walk(stage, topdown=False):
        if folder != str(stage) and not os.listdir(folder):
            os.rmdir(folder)


def calls(berth: str, host: str, path: str, me: str, stage: Path, keep: Path, clock: float, scopes: Iterable[str]) -> Calls:
    """The three command lines for the receiver BERTH, reached as HOST, its mirror at PATH."""
    if not LABEL_RE.match(me):
        raise ValueError(f"this host's name {me!r} is no plain label")
    ssh = os.environ.get("TEND_SSH") or SSH
    rsync = shlex.split(os.environ.get("TEND_RSYNC") or "rsync")

    def far(verb: str) -> list[str]:
        # one word: ssh joins its words and the far login's shell reads them again
        return [*shlex.split(ssh), host, shlex.join(["sh", "-c", FAR, "mirror", verb, path, me, berth, str(int(clock)), *scopes])]

    send = [*rsync, "-rt", "--checksum", "--delete", f"--exclude-from={keep}", "-e", ssh, f"{stage}/", f"{host}:{path}/{me}/"]
    return Calls(far("open"), send, far("stamp"))


def told(cmd: list[str]) -> str:
    """CMD as a dry run prints it, the far side's script by its name."""
    return shlex.join(cmd).replace(shlex.quote(shlex.quote(FAR))[1:-1], "<mirror_push.FAR>")


def _ssh_said(out: str) -> str:
    """ssh's own last line in OUT, or "". A line of rsync's, or one that could name a file, is never given (R7)."""
    for line in reversed(out.splitlines()):
        line = "".join(c for c in line if c.isprintable()).strip()
        if line and not line.startswith(("rsync", NAME_LINE)) and "/" not in line and ".jsonl" not in line:
            return line[:160]
    return ""


def _why(call: str, rc: int, out: str) -> str:
    if rc == 124:
        return f"{call} {out}"   # the runner's own words: no answer within its cap
    said = _ssh_said(out) if rc == 255 else FAR_SAYS.get(rc, "") if call != "rsync" else ""
    return f"{call} exit {rc}" + (f": {said}" if said else "")


def send_one(berth: str, three: Calls, run: Runner) -> Optional[str]:
    """Send to one receiver: None once the whole stage is there and stamped, else what failed."""
    rc, out = run(three.open, CALL_CAP)
    names = [line[len(NAME_LINE):] for line in out.splitlines() if line.startswith(NAME_LINE)]
    name = names[-1] if names and LABEL_RE.match(names[-1]) else ""
    if rc:
        return _why("open", rc, out) + (f", named {name}" if rc == 21 and name else "") + " — not sent to"
    if name != berth:   # exit 0 and no name of its own: whatever ran there, it was not the script
        return f"open: it does not say it is {berth} — not sent to"
    rc, out = run(three.send, None)
    if rc:   # 24 too: the stage is private, so nothing vanishes from it
        return _why("rsync", rc, out) + " — not stamped"
    rc, out = run(three.stamp, CALL_CAP)
    return _why("stamp", rc, out) + " — sent, not stamped" if rc else None
