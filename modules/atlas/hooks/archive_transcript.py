#!/usr/bin/env python3
"""SessionEnd hook: keep a copy of this session's transcript outside Claude Code's 30-day sweep.

Claude Code deletes .claude/projects/<project>/<session>.jsonl in the home folder after
`cleanupPeriodDays` (default 30). The transcript is the only record of a discussion-only turn —
checkpoint commits carry prompts only for turns that changed files — and it is what Aurora's
dream reads weekly. So: copy it, plus the project's auto-summary index, to
transcripts/<repo>/<date>-<session8>.jsonl in the projects folder. Outside git on purpose: 127 MB
in nine days on the first machine, and a transcript can contain a token pasted in passing.

The copy drops Claude Code's per-request records (`api-request`, `api-request-blob`,
`api-request-shape`, since 2.1.300): each repeats the system prompt, the tools and every
always-loaded file, and together they were 55 % of a session file and took the archive from about
200 MB a day to 880 (sextant 2026-10-19 F1(a); D28, answered A in embark 2026-10-24 D12). Every
other record is kept as written, and a line that does not parse is kept too.

Wire it on SessionEnd with an absolute path, in the user settings so every project gets it
(on the owner's Macs the overlay's `bootstrap.sh --hooks` does).

Stdlib only. Never blocks: any failure is printed and the hook exits 0.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ARCHIVE = Path(os.environ.get("CLAUDE_TRANSCRIPT_ARCHIVE") or Path.home() / "projects" / "transcripts").expanduser()


STALE_TMP = 600  # seconds: a temporary copy older than this was left by a killed hook
DROP = "api-request"  # the type of each per-request record starts with it


def kept(line: bytes) -> bool:
    """False for a per-request record. Only a line naming the type is parsed: the rest are kept as
    they are, cheaply, and a line that does not parse is kept rather than guessed at."""
    if b'"' + DROP.encode() not in line:
        return True
    try:
        return not str(json.loads(line).get("type") or "").startswith(DROP)
    except (ValueError, AttributeError):
        return True


def kept_size(path: Path) -> int:
    """The kept bytes of a copy already archived. A last line with no newline was still being written
    when it was copied: it may be a per-request record that drops once complete, so it is left out of
    the measure, or the fuller copy that follows would read smaller and be refused."""
    with open(path, "rb") as f:
        return sum(len(line) for line in f if line.endswith(b"\n") and kept(line))


def archive(src: Path, dest: Path) -> None:
    """Copy `src` to `dest` without the per-request records. Grow-only: SessionEnd can fire more
    than once for one session (after a clear, and again when it is continued), and the source only
    grows, so a copy smaller than the one there already is never written. Both sides are measured
    without the records: a copy archived whole before they were dropped would otherwise outweigh
    every later one, and a continued session would never be archived again. The write goes through
    a temporary file beside `dest`, so a hook killed mid-copy leaves the old copy whole; a signal skips
    the cleanup below, so a temporary file of `dest` older than STALE_TMP is swept first."""
    for old in dest.parent.glob(f".{dest.name}.*"):
        try:
            if time.time() - old.stat().st_mtime > STALE_TMP:
                old.unlink()
        except OSError:
            pass
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as f:
            for line in f:
                if kept(line):
                    out.write(line)
        if dest.exists() and kept_size(dest) > os.path.getsize(tmp):
            os.unlink(tmp)
            return
        shutil.copystat(src, tmp)
        os.replace(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def repo_name(cwd: str) -> str:
    """Basename of the *main* checkout, so a worktree's sessions file with its repo."""
    try:
        common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=cwd, capture_output=True,
                                text=True, timeout=5).stdout.strip()
        if common:
            return Path(os.path.join(cwd, common)).resolve().parent.name
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        pass
    return Path(cwd).name or "unknown"


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    src = data.get("transcript_path")
    if not src or not os.path.isfile(src) or os.path.getsize(src) == 0:
        return 0
    session = str(data.get("session_id", "session"))[:8]
    dest_dir = ARCHIVE / repo_name(data.get("cwd") or os.getcwd())
    dest_dir.mkdir(parents=True, exist_ok=True)
    day = datetime.date.fromtimestamp(os.path.getmtime(src)).isoformat()
    dest = dest_dir / f"{day}-{session}.jsonl"
    archive(Path(src), dest)
    # Subagent transcripts live beside the session file in <session-id>/subagents/ (agent-*.jsonl
    # plus a .meta.json naming the agent type). Without them, which agent spent what is lost at the
    # 30-day sweep; bin/usage-report reads them (usage-report D5, 2026-09-22). Same grow-only rule,
    # and the same records dropped from each transcript; the .meta.json files are copied as they are.
    subs = Path(src).with_suffix("") / "subagents"
    if subs.is_dir():
        sub_dest = dest_dir / f"{day}-{session}" / "subagents"
        sub_dest.mkdir(parents=True, exist_ok=True)
        for f in subs.iterdir():
            t = sub_dest / f.name
            if not f.is_file():
                continue
            if f.suffix == ".jsonl":
                archive(f, t)
            elif not t.exists() or t.stat().st_size < f.stat().st_size:
                shutil.copy2(f, t)
    index = Path(src).parent / "sessions-index.json"  # Claude Code's own per-session summaries
    if index.is_file():
        shutil.copy2(index, dest_dir / "sessions-index.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # never block a session from ending
        print(f"archive_transcript: {e}", file=sys.stderr)
        sys.exit(0)
