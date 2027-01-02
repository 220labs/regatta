"""Recording cutter and whole-file gate for `navigate recordings add` (S2).

Verifies ownership before touching any input file, enforces the two-looks
whole-file rule (R2), deduplicates identical bytes, tracks parts ordered by
start time and new versions under a known part id (R4), and invokes ffprobe
and ffmpeg only through an opaque symlink inside a mode-0700 folder (R17).

Privacy (R17, R20): never logs, prints, or stores input filenames, paths,
meeting titles, or raw ffmpeg stderr. Stdlib only, Python 3.9 compatible.
"""
import contextlib
import datetime
import errno
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

WHOLE_WAIT_S = 600
CHUNK_SECONDS = 300
MAX_CHUNK_SECONDS = 3600
MAX_DURATION_S = 365 * 86400.0
FFPROBE_TIMEOUT_S = 60.0
FFMPEG_TIMEOUT_S = 600.0
SF_DATALESS = 0x40000000
CHUNK_NAME_RE = re.compile(r"^chunk-(\d+)\.wav$")
SAFE_MEDIA_EXTS = frozenset({
    ".mp4", ".m4a", ".m4v", ".mov", ".mkv", ".webm",
    ".wav", ".mp3", ".ogg", ".flac", ".aac", ".ts",
})
BITMAP_SUBTITLE_CODECS = frozenset({
    "dvd_subtitle", "hdmv_pgs_subtitle", "dvb_subtitle", "xsub",
})
NOT_DOWNLOADED_ERRNOS = frozenset(
    e for e in (
        getattr(errno, "ENODATA", None),
        errno.ETIMEDOUT,
        getattr(errno, "ECANCELED", None),
        errno.EAGAIN,
    ) if e is not None
)
PART_ID_RE = re.compile(r"^p-[0-9a-f]{16}$")
VERSION_DIR_RE = re.compile(r"^v\d+$")
# What ffmpeg says, at exit 0, of an mp4 or a Matroska file whose bytes stop before its index does.
CUT_SHORT_MARKS = ("partial file", "file ended prematurely")
SHORT_SOUND_S = 5.0

_WAIT_MESSAGES = {
    "first_look": "first look recorded; waiting for a matching look 10 minutes later",
    "settling": "file unchanged; waiting for the 10-minute whole-file check",
    "growing": "growing file (size or mtime changed); waiting for it to settle",
    "no_index": "file has no readable index or duration yet",
    "incomplete": "file ends before its sound does; waiting for the rest",
    "not_downloaded": "file is not downloaded yet",
    "not_permitted": "reading the file is not permitted yet",
}

_REC_MOD: Any = None


class CutError(Exception):
    """Recording add or cut failed."""


class CutRefused(CutError):
    """Recording add refused (ownership, invalid id, or invalid file kind)."""


class FileIncomplete(CutError):
    """The file's index names more sound than its bytes hold."""


class ToolMissing(CutError):
    """ffmpeg or ffprobe is not installed."""


def _rec() -> Any:
    """Return the loaded sibling recordingslib module without duplicating its module object."""
    global _REC_MOD
    if _REC_MOD is not None:
        return _REC_MOD
    names = ("navigate_recordingslib", "recordingslib") if __name__.startswith("navigate_") else ("recordingslib", "navigate_recordingslib")
    for name in names:
        mod = sys.modules.get(name)
        if mod is not None:
            _REC_MOD = mod
            return mod
    import recordingslib  # type: ignore[import-not-found]
    _REC_MOD = recordingslib
    return _REC_MOD


def work_dir(state_dir: Path, rec_id: str) -> Path:
    """Per-meeting working root under `<state_dir>/work/<rec_id>`."""
    return state_dir / "work" / rec_id


def _ensure_tree_0700(root: Path, *parts: str) -> Path:
    """Ensure `root` and each nested component exist with mode 0700."""
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    cur = root
    for part in parts:
        cur = cur / part
        cur.mkdir(exist_ok=True)
        os.chmod(cur, 0o700)
    return cur


def _validate_path_text(file_path: Union[str, Path]) -> str:
    raw = os.fspath(file_path)
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise CutRefused("invalid recording file path")
    try:
        os.fsencode(raw)
    except UnicodeEncodeError:
        raise CutRefused("invalid recording file path") from None
    return raw


def part_key_for(source_id: Optional[str], file_path: Optional[Union[str, Path]] = None) -> str:
    """Deterministic opaque `p-<16 hex>` part key from an explicit id or canonical path."""
    if source_id is not None:
        if not isinstance(source_id, str) or not source_id.strip() or any(c in source_id for c in "\x00\r\n"):
            raise CutRefused("invalid part id")
        raw = ("id\x00" + source_id.strip()).encode("utf-8")
        return "p-" + hashlib.sha256(raw).hexdigest()[:16]
    if file_path is None:
        raise CutRefused("recording file path is required")
    real_path = os.path.realpath(_validate_path_text(file_path))
    raw = b"path\x00" + os.fsencode(real_path)
    return "p-" + hashlib.sha256(raw).hexdigest()[:16]


def _part_key_in_row(row: Dict[str, Any], part_id: Optional[str], real_path: str) -> str:
    """The part key for `add`: an id this tool printed for this meeting stands as it is, any other is hashed."""
    if isinstance(part_id, str) and PART_ID_RE.fullmatch(part_id.strip()):
        known = part_id.strip()
        if _find_by_part(list(row.get("parts") or ()), known) or known in (row.get("pending_looks") or {}):
            return known
    return part_key_for(part_id, real_path)


def _refuse_reused_path(part_key: str) -> CutRefused:
    """A path is no file id: another recording under a used name must not replace the part made from it (R4)."""
    return CutRefused(f"this path already gave part {part_key}: pass --part-id {part_key} to replace it, "
                      "or another --part-id to add a part")


def _safe_ext(path: Path) -> str:
    ext = path.suffix.lower()
    return ext if ext in SAFE_MEDIA_EXTS else ".media"


def _resolve_tool(explicit: Optional[str], env_name: str, default_name: str) -> str:
    raw = explicit or os.environ.get(env_name)
    if raw:
        if "\x00" in raw:
            raise ToolMissing(f"{default_name} not found: run `navigate setup`")
        try:
            os.fsencode(raw)
        except UnicodeEncodeError:
            raise ToolMissing(f"{default_name} not found: run `navigate setup`") from None
        found = shutil.which(raw) if os.path.sep not in raw else (raw if os.path.isfile(raw) and os.access(raw, os.X_OK) else None)
    else:
        found = shutil.which(default_name)
    if not found:
        raise ToolMissing(f"{default_name} not found: run `navigate setup`")
    parent, leaf = os.path.split(found)
    return os.path.join(os.path.realpath(parent or "."), leaf)


def _same_stat(a: os.stat_result, b: os.stat_result) -> bool:
    return (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) == (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns)


def _has_icloud_placeholder(path: Path) -> bool:
    name = path.name
    if not name or name in (".", "..") or (name.startswith(".") and name.endswith(".icloud")):
        return False
    try:
        os.lstat(str(path.with_name(f".{name}.icloud")))
        return True
    except OSError:
        return False


def _inspect_file(path: Path) -> Tuple[Optional[os.stat_result], Optional[str]]:
    """Inspect file availability without reading content; returns (stat, wait_reason)."""
    try:
        st = os.stat(str(path))
    except PermissionError:
        return None, "not_permitted"
    except FileNotFoundError:
        if _has_icloud_placeholder(path):
            return None, "not_downloaded"
        raise CutRefused("recording file not found") from None
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return None, "not_permitted"
        if e.errno in NOT_DOWNLOADED_ERRNOS:
            return None, "not_downloaded"
        raise CutError(f"cannot inspect recording file: {e.strerror or type(e).__name__}") from None

    if not stat.S_ISREG(st.st_mode):
        raise CutRefused("recording path is not a regular file")
    if path.name.startswith(".") and path.name.endswith(".icloud"):
        return None, "not_downloaded"
    if getattr(st, "st_flags", 0) & SF_DATALESS:
        return None, "not_downloaded"
    if st.st_size == 0:
        return None, "not_downloaded"
    if st.st_size >= 4096 and getattr(st, "st_blocks", 1) == 0:
        return None, "not_downloaded"

    try:
        fd = os.open(str(path), os.O_RDONLY)
    except PermissionError:
        return None, "not_permitted"
    except FileNotFoundError:
        if _has_icloud_placeholder(path):
            return None, "not_downloaded"
        raise CutRefused("recording file not found") from None
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return None, "not_permitted"
        if e.errno in NOT_DOWNLOADED_ERRNOS:
            return None, "not_downloaded"
        raise CutError(f"cannot open recording file: {e.strerror or type(e).__name__}") from None
    try:
        fst = os.fstat(fd)
    finally:
        os.close(fd)
    if not stat.S_ISREG(fst.st_mode):
        raise CutRefused("recording path is not a regular file")
    if not _same_stat(st, fst):
        return None, "growing"
    return fst, None


def _hash_file(path: Path, expected: os.stat_result) -> Tuple[Optional[str], Optional[str]]:
    """Stream SHA-256 of `path`, verifying identity, size and mtime hold across the read."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except PermissionError:
        return None, "not_permitted"
    except FileNotFoundError:
        if _has_icloud_placeholder(path):
            return None, "not_downloaded"
        raise CutRefused("recording file not found") from None
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return None, "not_permitted"
        if e.errno in NOT_DOWNLOADED_ERRNOS:
            return None, "not_downloaded"
        raise CutError(f"cannot read recording file: {e.strerror or type(e).__name__}") from None
    h = hashlib.sha256()
    total = 0
    try:
        if not _same_stat(os.fstat(fd), expected):
            return None, "growing"
        with os.fdopen(fd, "rb", closefd=False) as fh:
            while True:
                buf = fh.read(1024 * 1024)
                if not buf:
                    break
                total += len(buf)
                h.update(buf)
        if total != expected.st_size or not _same_stat(os.fstat(fd), expected):
            return None, "growing"
    except PermissionError:
        return None, "not_permitted"
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return None, "not_permitted"
        if e.errno in NOT_DOWNLOADED_ERRNOS:
            return None, "not_downloaded"
        raise CutError(f"cannot read recording file: {e.strerror or type(e).__name__}") from None
    finally:
        os.close(fd)
    try:
        after = os.stat(str(path))
    except PermissionError:
        return None, "not_permitted"
    except FileNotFoundError:
        if _has_icloud_placeholder(path):
            return None, "not_downloaded"
        return None, "growing"
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EPERM):
            return None, "not_permitted"
        if e.errno in NOT_DOWNLOADED_ERRNOS:
            return None, "not_downloaded"
        return None, "growing"
    if not _same_stat(after, expected):
        return None, "growing"
    return h.hexdigest(), None


def _recheck_file(path: Path) -> Tuple[Optional[os.stat_result], Optional[str]]:
    """Re-inspect `path` after a hash, probe, or cut phase; returns (stat_or_none, wait_reason_or_none)."""
    try:
        return _inspect_file(path)
    except CutError:
        return None, "growing"


def _probe_media(
    link_path: Path, ffprobe_bin: str, timeout_s: float = FFPROBE_TIMEOUT_S,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Probe duration, streams and optional creation_time via an opaque link."""
    rec = _rec()
    cmd = [
        ffprobe_bin, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(link_path),
    ]
    try:
        r = subprocess.run(
            cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=timeout_s, cwd=str(link_path.parent),
        )
    except FileNotFoundError:
        raise ToolMissing("ffprobe not found: run `navigate setup`") from None
    except subprocess.TimeoutExpired:
        raise CutError("ffprobe timed out") from None
    except OSError as e:
        raise CutError(f"ffprobe failed to start: {e.strerror or type(e).__name__}") from None
    if r.returncode < 0:
        raise CutError("ffprobe stopped by a signal: check the ffmpeg install")
    if r.returncode != 0:
        return None, "no_index"
    try:
        info = json.loads(r.stdout)
    except (ValueError, RecursionError):
        return None, "no_index"
    if not isinstance(info, dict):
        return None, "no_index"
    fmt = info.get("format") if isinstance(info.get("format"), dict) else {}
    raw_dur = fmt.get("duration")
    try:
        dur = float(raw_dur)
    except (TypeError, ValueError):
        return None, "no_index"
    if not math.isfinite(dur) or dur <= 0.0 or dur > MAX_DURATION_S:
        return None, "no_index"

    streams = [s for s in (info.get("streams") or ()) if isinstance(s, dict)]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if not audio:
        raise CutRefused("the recording has no sound track")
    audio_end: Optional[float] = None
    if len(audio) == 1:
        with contextlib.suppress(KeyError, TypeError, ValueError):
            # ffmpeg moves the file's own start to zero before it cuts (a .ts whose sound comes after its picture: the
            # sound's), so the sound's end is counted from there
            end = float(audio[0].get("start_time") or 0.0) + float(audio[0]["duration"])
            end -= float(fmt.get("start_time") or 0.0)
            audio_end = end if math.isfinite(end) else None
    has_subtitle = False
    sub_idx: Optional[int] = None
    for s in streams:
        if s.get("codec_type") == "subtitle":
            codec = str(s.get("codec_name") or "").strip().lower()
            if codec not in BITMAP_SUBTITLE_CODECS:
                has_subtitle = True
                idx = s.get("index")
                if isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0:
                    sub_idx = idx
                break

    creation_iso: Optional[str] = None
    tag_sources = [fmt.get("tags")] + [s.get("tags") for s in streams]
    for tags in tag_sources:
        if not isinstance(tags, dict):
            continue
        for k, v in tags.items():
            if isinstance(k, str) and k.lower() == "creation_time" and isinstance(v, str):
                with contextlib.suppress(ValueError, OverflowError):
                    creation_iso = rec.rfc3339(rec.parse_rfc3339(v))
                    break
        if creation_iso:
            break

    return {
        "duration_s": round(dur, 3),
        "audio_end_s": audio_end,
        "has_subtitle": has_subtitle,
        "subtitle_index": sub_idx,
        "creation_time": creation_iso,
    }, None


def _wav_duration(path: Path) -> Optional[float]:
    try:
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate()
            frames = wf.getnframes()
            if rate > 0 and frames > 0:
                return frames / float(rate)
    except (OSError, wave.Error, EOFError):
        return None
    return None


def _sorted_chunk_files(out_dir: Path) -> List[Path]:
    """Return `chunk-<N>.wav` files sorted numerically by chunk index."""
    indexed: List[Tuple[int, str, Path]] = []
    for p in out_dir.glob("chunk-*.wav"):
        m = CHUNK_NAME_RE.fullmatch(p.name)
        if m is None:
            raise CutError("ffmpeg produced unexpected chunk filename")
        indexed.append((int(m.group(1)), p.name, p))
    indexed.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in indexed]


def _extract_captions(
    link_path: Path, out_dir: Path, subtitle_index: Optional[int], ffmpeg_bin: str, timeout_s: float,
) -> Tuple[bool, bool]:
    """Write the caption stream to `out_dir`/captions.srt; returns (has_captions, captions_error)."""
    has_captions = captions_error = False
    same_parent = out_dir.parent == link_path.parent
    cap_out = out_dir / "captions.srt"
    cap_arg = f"{out_dir.name}/captions.srt" if same_parent else str(cap_out)
    map_spec = f"0:{subtitle_index}" if subtitle_index is not None else "0:s:0"
    sub_cmd = [
        ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y",
        "-i", str(link_path),
        "-map", map_spec, "-f", "srt",
        cap_arg,
    ]
    try:
        rs = subprocess.run(
            sub_cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=timeout_s, cwd=str(link_path.parent),
        )
    except FileNotFoundError:
        raise ToolMissing("ffmpeg not found: run `navigate setup`") from None
    except subprocess.TimeoutExpired:
        raise CutError("ffmpeg timed out extracting captions") from None
    except OSError as e:
        raise CutError(f"ffmpeg failed to start: {e.strerror or type(e).__name__}") from None
    if rs.returncode < 0:
        raise CutError("ffmpeg stopped by a signal extracting captions: check the ffmpeg install")
    if rs.returncode != 0:
        captions_error = True
        with contextlib.suppress(OSError):
            cap_out.unlink()
    elif cap_out.is_file():
        os.chmod(cap_out, 0o600)
        try:
            text = cap_out.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        if text.strip():
            has_captions = True
        else:
            with contextlib.suppress(OSError):
                cap_out.unlink()
    return has_captions, captions_error


def _cut_media(
    link_path: Path,
    out_dir: Path,
    duration_s: float,
    has_subtitle: bool,
    subtitle_index: Optional[int],
    chunk_s: int,
    ffmpeg_bin: str,
    timeout_s: float = FFMPEG_TIMEOUT_S,
    audio_end_s: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], bool, bool]:
    """Extract 16 kHz mono WAV chunks and any caption stream into `out_dir`.

    Returns (chunks, has_captions, captions_error); a caption stream ffmpeg cannot read never costs the sound.
    """
    same_parent = out_dir.parent == link_path.parent
    seg_out = f"{out_dir.name}/chunk-%04d.wav" if same_parent else os.path.join(
        str(out_dir).replace("%", "%%"), "chunk-%04d.wav",
    )
    # The resampler fills a late start and gaps with silence, so chunk times are the container's, as the captions' are;
    # without -map_metadata the container's title would be written into the chunks (R17).
    audio_cmd = [
        ffmpeg_bin, "-nostdin", "-loglevel", "error", "-y",
        "-i", str(link_path),
        "-vn", "-map_metadata", "-1", "-map_chapters", "-1",
        "-af", "aresample=async=1:first_pts=0", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        "-f", "segment", "-segment_time", str(int(chunk_s)), "-reset_timestamps", "1",
        seg_out,
    ]
    try:
        r = subprocess.run(
            audio_cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=timeout_s, cwd=str(link_path.parent),
        )
    except FileNotFoundError:
        raise ToolMissing("ffmpeg not found: run `navigate setup`") from None
    except subprocess.TimeoutExpired:
        raise CutError("ffmpeg timed out cutting sound chunks") from None
    except OSError as e:
        raise CutError(f"ffmpeg failed to start: {e.strerror or type(e).__name__}") from None
    said = r.stderr.lower()
    if any(mark in said for mark in CUT_SHORT_MARKS):
        raise FileIncomplete("the recording's bytes stop before its index does")
    if r.returncode != 0:
        raise CutError("ffmpeg failed cutting sound chunks")

    chunk_files = _sorted_chunk_files(out_dir)
    if not chunk_files:
        raise CutError("ffmpeg produced no sound chunks")

    chunks: List[Dict[str, Any]] = []
    cursor = 0.0
    for idx, cf in enumerate(chunk_files):
        os.chmod(cf, 0o600)
        cdur = _wav_duration(cf)
        if cdur is None:
            cdur = min(float(chunk_s), max(0.0, duration_s - cursor))
        raw_end = cursor + cdur
        if idx == len(chunk_files) - 1 and duration_s >= cursor and abs(raw_end - duration_s) < 1.0:
            end_s = min(duration_s, raw_end)
        else:
            end_s = raw_end
        chunks.append({
            "index": idx,
            "name": cf.name,
            "start_s": round(cursor, 3),
            "end_s": round(end_s, 3),
        })
        cursor = end_s
    if audio_end_s is not None and cursor < audio_end_s - SHORT_SOUND_S:
        raise FileIncomplete("the recording holds less sound than its index names")

    has_captions, captions_error = _extract_captions(
        link_path, out_dir, subtitle_index, ffmpeg_bin, timeout_s,
    ) if has_subtitle else (False, False)
    return chunks, has_captions, captions_error


def _load_own_row(state_dir: Path, rec_id: str) -> Tuple[Path, Dict[str, Any]]:
    """Read `<state_dir>/meetings/<rec_id>.json` and refuse unless `owner == 'own'`."""
    rec = _rec()
    if not isinstance(rec_id, str) or not rec.OPAQUE_ID_RE.fullmatch(rec_id):
        raise CutRefused("invalid recording id")
    row_path = state_dir / "meetings" / (rec_id + ".json")
    if not row_path.is_file():
        raise CutRefused(f"unknown recording id {rec_id} (run `navigate recordings plan` first)")
    try:
        row = json.loads(row_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise CutRefused(f"state row {rec_id} cannot be read") from None
    if not isinstance(row, dict):
        raise CutRefused(f"state row {rec_id} is malformed")
    if row.get("owner") != "own":
        raise CutRefused(f"recording {rec_id} is not own; refusing before opening file")
    return row_path, row


def _wait_result(rec_id: str, part_key: str, reason: str, remaining_s: Optional[int] = None) -> Dict[str, Any]:
    res: Dict[str, Any] = {
        "id": rec_id,
        "part_id": part_key,
        "status": "wait",
        "reason": reason,
        "message": _WAIT_MESSAGES[reason],
    }
    if remaining_s is not None:
        res["wait_s"] = max(0, int(remaining_s))
    return res


def _dup_result(rec_id: str, existing: Dict[str, Any], replaced: bool = False) -> Dict[str, Any]:
    """`replaced`: the bytes are an earlier version's, whose sound is no longer kept."""
    return {
        "id": rec_id,
        "part_id": existing["part_id"],
        "version": existing["version"],
        "status": "duplicate",
        "replaced": replaced,
        "started": existing.get("started"),
        "chunks": len(existing.get("chunks") or ()),
        "has_captions": bool(existing.get("has_captions")),
    }


def _find_by_sha(parts: List[Dict[str, Any]], digest: str, add_replaced: bool) -> Tuple[Optional[Dict[str, Any]], bool]:
    """The part holding these bytes and False, else the part that replaced them and True (never with `add_replaced`)."""
    for p in parts:
        if isinstance(p, dict) and p.get("sha256") == digest:
            return p, False
    for p in parts if not add_replaced else ():
        if isinstance(p, dict) and any(
            isinstance(pv, dict) and pv.get("sha256") == digest for pv in p.get("prior_versions") or ()
        ):
            return p, True
    return None, False


def _by_start(parts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(parts, key=lambda p: (str(p.get("started") or ""), str(p.get("part_id") or "")))


def _correct_start(row: Dict[str, Any], part: Dict[str, Any], part_key: str, started_iso: Optional[str]) -> bool:
    """Take a given start for bytes already cut: a guessed one (the file's own time) may order the parts wrongly.

    A copy under another id corrects a guess only: a start given for the part itself stands.
    """
    if started_iso is None or (part.get("started_given") and
                               (part["part_id"] != part_key or part.get("started") == started_iso)):
        return False
    part.update({"started": started_iso, "started_given": True})
    row["parts"] = _by_start(row["parts"])
    return True


def _settle_dup(
    row: Dict[str, Any], dup: Dict[str, Any], replaced: bool, part_key: str, st: os.stat_result,
    started_iso: Optional[str],
) -> None:
    """Remember a duplicate's size and time, so the next look at the same file is not a first look again."""
    if replaced:
        return   # its looks stand: adding it with `add_replaced` then needs no second wait
    _correct_start(row, dup, part_key, started_iso)
    _clear_pending(row, part_key)
    seen = {"size": int(st.st_size), "mtime_ns": int(st.st_mtime_ns)}
    if dup["part_id"] == part_key:
        dup.update(seen)
    else:
        row["copies"] = dict(row.get("copies") or {}, **{part_key: seen})


def _find_by_part(parts: List[Dict[str, Any]], part_key: str) -> Optional[Dict[str, Any]]:
    for p in parts:
        if isinstance(p, dict) and p.get("part_id") == part_key:
            return p
    return None


def _record_pending(row: Dict[str, Any], part_key: str, st: os.stat_result, now_iso: str, reset: bool) -> None:
    pending = dict(row.get("pending_looks") or {})
    prev = pending.get(part_key) if isinstance(pending.get(part_key), dict) else None
    first = now_iso if (reset or not prev or not isinstance(prev.get("first_seen"), str)) else prev["first_seen"]
    pending[part_key] = {
        "size": int(st.st_size),
        "mtime_ns": int(st.st_mtime_ns),
        "first_seen": first,
        "last_seen": now_iso,
    }
    row["pending_looks"] = pending
    row["updated"] = now_iso


def _clear_pending(row: Dict[str, Any], part_key: str) -> None:
    pending = dict(row.get("pending_looks") or {})
    pending.pop(part_key, None)
    if pending:
        row["pending_looks"] = pending
    else:
        row.pop("pending_looks", None)


def _drop_pending_if_present(row_path: Path, row: Dict[str, Any], part_key: str, now_iso: str) -> None:
    pending = row.get("pending_looks")
    if isinstance(pending, dict) and part_key in pending:
        _clear_pending(row, part_key)
        row["updated"] = now_iso
        _rec().write_json_0600(row_path, row)


def _hash_or_wait(
    row_path: Path,
    row: Dict[str, Any],
    rec_id: str,
    part_key: str,
    path: Path,
    st: os.stat_result,
    settle_s: float,
    now_fn: Callable[[], datetime.datetime],
    log_path: Optional[Path],
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    rec = _rec()
    try:
        digest, hash_why = _hash_file(path, st)
    except CutError:
        _drop_pending_if_present(row_path, row, part_key, rec.rfc3339(now_fn()))
        raise
    if hash_why is not None:
        if hash_why == "growing":
            cur_st, cur_why = _recheck_file(path)
            obs_iso = rec.rfc3339(now_fn())
            if cur_why is not None:
                _drop_pending_if_present(row_path, row, part_key, obs_iso)
                rem = int(math.ceil(settle_s)) if cur_why == "growing" else None
                rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={cur_why}")
                return None, _wait_result(rec_id, part_key, cur_why, rem)
            assert cur_st is not None
            _record_pending(row, part_key, cur_st, obs_iso, reset=True)
            rec.write_json_0600(row_path, row)
            rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason=growing")
            return None, _wait_result(rec_id, part_key, "growing", int(math.ceil(settle_s)))
        _drop_pending_if_present(row_path, row, part_key, rec.rfc3339(now_fn()))
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={hash_why}")
        return None, _wait_result(rec_id, part_key, hash_why)
    assert digest is not None
    return digest, None


def _prepare_cut_locked(
    st_dir: Path,
    rec_id: str,
    file_path: Union[str, Path],
    part_id: Optional[str],
    settle_s: float,
    now_fn: Callable[[], datetime.datetime],
    log_path: Optional[Path],
    add_replaced: bool,
    started_iso: Optional[str],
) -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Path, str, os.stat_result, str]]]:
    """Phase 1 under lock: enforce own-only before touching file, check whole-file rule, hash & dedup."""
    rec = _rec()
    try:
        row_path, row = _load_own_row(st_dir, rec_id)
    except CutRefused:
        rec.append_log_0600(log_path, f"add\t{rec_id} status=refused")
        raise

    real_path = os.path.realpath(_validate_path_text(file_path))
    path = Path(real_path)
    part_key = _part_key_in_row(row, part_id, real_path)
    now_utc = now_fn()
    now_iso = rec.rfc3339(now_utc)

    try:
        st, wait_why = _inspect_file(path)
    except CutError:
        _drop_pending_if_present(row_path, row, part_key, now_iso)
        raise
    if wait_why is not None:
        _drop_pending_if_present(row_path, row, part_key, now_iso)
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={wait_why}")
        return _wait_result(rec_id, part_key, wait_why), None
    assert st is not None

    parts = list(row.get("parts") or ())
    existing_part = _find_by_part(parts, part_key)
    pending = (row.get("pending_looks") or {}).get(part_key)

    known = existing_part or (row.get("copies") or {}).get(part_key)
    if (
        isinstance(known, dict)
        and pending is None
        and known.get("size") == st.st_size
        and known.get("mtime_ns") == st.st_mtime_ns
    ):
        digest, wait_res = _hash_or_wait(row_path, row, rec_id, part_key, path, st, settle_s, now_fn, log_path)
        if wait_res is not None:
            return wait_res, None
        assert digest is not None
        same, was_replaced = _find_by_sha(parts, digest, add_replaced)
        if same is not None and not was_replaced:
            if _correct_start(row, same, part_key, started_iso):
                row["updated"] = now_iso
                rec.write_json_0600(row_path, row)
            rec.append_log_0600(log_path, f"add\t{rec_id} part={same['part_id']} status=duplicate")
            return _dup_result(rec_id, same), None

    def _look_again(why: str, wait_s: float, reset: bool = True) -> Tuple[Dict[str, Any], None]:
        _record_pending(row, part_key, st, now_iso, reset=reset)
        rec.write_json_0600(row_path, row)
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={why}")
        return _wait_result(rec_id, part_key, why, int(math.ceil(wait_s))), None

    if not isinstance(pending, dict):
        return _look_again("first_look", settle_s)

    if pending.get("size") != st.st_size or pending.get("mtime_ns") != st.st_mtime_ns:
        return _look_again("growing", settle_s)

    try:
        first_dt = rec.parse_rfc3339(str(pending.get("first_seen") or ""))
    except (ValueError, OverflowError):
        return _look_again("first_look", settle_s)

    elapsed = (now_utc - first_dt).total_seconds()
    if elapsed < settle_s:
        return _look_again("settling", settle_s - max(0.0, elapsed), reset=False)

    digest, wait_res = _hash_or_wait(row_path, row, rec_id, part_key, path, st, settle_s, now_fn, log_path)
    if wait_res is not None:
        return wait_res, None
    assert digest is not None

    dup, replaced = _find_by_sha(parts, digest, add_replaced)
    if dup is not None:
        _settle_dup(row, dup, replaced, part_key, st, started_iso)
        row["updated"] = rec.rfc3339(now_fn())
        rec.write_json_0600(row_path, row)
        rec.append_log_0600(log_path, f"add\t{rec_id} part={dup['part_id']} status=duplicate")
        return _dup_result(rec_id, dup, replaced), None
    if part_id is None and existing_part is not None:
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=refused")
        raise _refuse_reused_path(part_key)

    return None, (path, part_key, st, digest)


def _resolve_part_started(
    started_iso: Optional[str],
    probe: Dict[str, Any],
    existing: Optional[Dict[str, Any]],
    st: os.stat_result,
    fallback_iso: Optional[str] = None,
) -> str:
    if started_iso:
        return started_iso
    if existing is not None and existing.get("started_given") and isinstance(existing.get("started"), str):
        return existing["started"]
    if probe.get("creation_time"):
        return str(probe["creation_time"])
    if existing is not None and isinstance(existing.get("started"), str):
        return existing["started"]
    rec = _rec()
    try:
        mtime_dt = datetime.datetime.fromtimestamp(st.st_mtime_ns / 1e9, tz=datetime.timezone.utc)
        started_dt = mtime_dt - datetime.timedelta(seconds=float(probe["duration_s"]))
        return rec.rfc3339(started_dt)
    except (OverflowError, ValueError, OSError, TypeError):
        return fallback_iso or rec.rfc3339(datetime.datetime.now(datetime.timezone.utc))


def _commit_cut_locked(
    st_dir: Path,
    meeting_work: Path,
    rec_id: str,
    part_key: str,
    digest: str,
    st: os.stat_result,
    probe: Dict[str, Any],
    chunks: List[Dict[str, Any]],
    has_captions: bool,
    captions_error: bool,
    out_stage: Path,
    started_iso: Optional[str],
    now_iso: str,
    log_path: Optional[Path],
    by_path: bool,
    add_replaced: bool,
) -> Dict[str, Any]:
    """Phase 3 under lock: re-check ownership & dedup, promote version dir, persist state row."""
    rec = _rec()
    row_path, row = _load_own_row(st_dir, rec_id)
    parts = list(row.get("parts") or ())
    dup, replaced = _find_by_sha(parts, digest, add_replaced)
    if dup is not None:
        _settle_dup(row, dup, replaced, part_key, st, started_iso)
        row["updated"] = now_iso
        rec.write_json_0600(row_path, row)
        rec.append_log_0600(log_path, f"add\t{rec_id} part={dup['part_id']} status=duplicate")
        return _dup_result(rec_id, dup, replaced)

    existing = _find_by_part(parts, part_key)
    if existing is not None and by_path:
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=refused")
        raise _refuse_reused_path(part_key)
    if existing is not None:
        old_ver: Optional[int] = int(existing.get("version") or 1)
        version = old_ver + 1
        prior = list(existing.get("prior_versions") or ())
        prior.append({"version": old_ver, "sha256": existing.get("sha256"), "replaced_at": now_iso})
        added_at = str(existing.get("added") or now_iso)
    else:
        old_ver, version, prior, added_at = None, 1, [], now_iso

    part_started = _resolve_part_started(started_iso, probe, existing, st, fallback_iso=now_iso)
    part_root = _ensure_tree_0700(meeting_work, "parts", part_key)
    final_ver_dir = part_root / f"v{version}"
    if final_ver_dir.exists():
        shutil.rmtree(final_ver_dir)
    os.replace(str(out_stage), str(final_ver_dir))
    os.chmod(final_ver_dir, 0o700)

    rel_prefix = f"parts/{part_key}/v{version}"
    rel_chunks = [
        {"index": c["index"], "file": f"{rel_prefix}/{c['name']}", "start_s": c["start_s"], "end_s": c["end_s"]}
        for c in chunks
    ]
    part_entry: Dict[str, Any] = {
        "part_id": part_key, "version": version, "sha256": digest,
        "size": int(st.st_size), "mtime_ns": int(st.st_mtime_ns),
        "started": part_started, "duration_s": probe["duration_s"],
        "started_given": started_iso is not None or bool(existing and existing.get("started_given")),
        "has_captions": has_captions, "captions_error": captions_error,
        "captions_file": f"{rel_prefix}/captions.srt" if has_captions else None,
        "chunks": rel_chunks, "added": added_at, "updated": now_iso, "prior_versions": prior,
    }
    new_parts = [p for p in parts if not (isinstance(p, dict) and p.get("part_id") == part_key)]
    new_parts.append(part_entry)
    row["parts"] = _by_start(new_parts)
    _clear_pending(row, part_key)
    row["updated"] = now_iso
    try:
        rec.write_json_0600(row_path, row)
    except OSError:
        with contextlib.suppress(OSError):
            shutil.rmtree(final_ver_dir)
        raise
    # Every other version, not the last alone: a run killed here before left one no row names
    for old in list(part_root.iterdir()):
        if old != final_ver_dir and VERSION_DIR_RE.fullmatch(old.name):
            with contextlib.suppress(OSError):
                shutil.rmtree(old)

    return {
        "id": rec_id, "part_id": part_key, "version": version, "replaced_version": old_ver,
        "status": "cut", "started": part_started, "duration_s": probe["duration_s"],
        "chunks": len(chunks), "has_captions": has_captions, "captions_error": captions_error,
        "parts_total": len(new_parts),
    }


def _check_post_cut(
    st_dir: Path,
    rec_id: str,
    part_key: str,
    path: Path,
    st: os.stat_result,
    settle_s: float,
    now_fn: Callable[[], datetime.datetime],
    log_path: Optional[Path],
) -> Optional[Dict[str, Any]]:
    rec = _rec()
    cur_st, cur_why = _recheck_file(path)
    if cur_why is None and cur_st is not None and _same_stat(cur_st, st):
        return None
    obs_iso = rec.rfc3339(now_fn())
    reason = cur_why or "growing"
    rem = int(math.ceil(settle_s)) if reason == "growing" else None
    with rec._locked(st_dir):
        row_path, row = _load_own_row(st_dir, rec_id)
        if cur_why is None and cur_st is not None:
            _record_pending(row, part_key, cur_st, obs_iso, reset=True)
            rec.write_json_0600(row_path, row)
        else:
            _drop_pending_if_present(row_path, row, part_key, obs_iso)
    rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={reason}")
    return _wait_result(rec_id, part_key, reason, rem)


def _probe_and_cut(
    st_dir: Path,
    rec_id: str,
    part_key: str,
    path: Path,
    st: os.stat_result,
    link_path: Path,
    out_stage: Path,
    chunk_seconds: int,
    settle_s: float,
    now_fn: Callable[[], datetime.datetime],
    log_path: Optional[Path],
    probe_exe: str,
    ffmpeg_exe: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Dict[str, Any], List[Dict[str, Any]], bool, bool]]]:
    """Run unlocked ffprobe/ffmpeg through `link_path`, re-checking `path` on any failure or change."""
    rec = _rec()

    def _not_whole(why: str) -> Dict[str, Any]:
        """Wait with the looks kept: the file stands still, yet what it holds is not all of it."""
        with rec._locked(st_dir):
            row_path, row = _load_own_row(st_dir, rec_id)
            _record_pending(row, part_key, st, rec.rfc3339(now_fn()), reset=False)
            rec.write_json_0600(row_path, row)
        rec.append_log_0600(log_path, f"add\t{rec_id} part={part_key} status=wait reason={why}")
        return _wait_result(rec_id, part_key, why)

    try:
        probe, probe_why = _probe_media(link_path, probe_exe)
    except ToolMissing:
        raise
    except CutError:
        post_wait = _check_post_cut(st_dir, rec_id, part_key, path, st, settle_s, now_fn, log_path)
        if post_wait is not None:
            return post_wait, None
        raise
    if probe_why is not None:
        post_wait = _check_post_cut(st_dir, rec_id, part_key, path, st, settle_s, now_fn, log_path)
        if post_wait is not None:
            return post_wait, None
        return _not_whole(probe_why), None
    assert probe is not None

    try:
        chunks, has_captions, captions_error = _cut_media(
            link_path, out_stage, probe["duration_s"], probe["has_subtitle"],
            probe["subtitle_index"], chunk_seconds, ffmpeg_exe, audio_end_s=probe["audio_end_s"],
        )
    except ToolMissing:
        raise
    except CutError as e:
        post_wait = _check_post_cut(st_dir, rec_id, part_key, path, st, settle_s, now_fn, log_path)
        if post_wait is not None:
            return post_wait, None
        if isinstance(e, FileIncomplete):
            return _not_whole("incomplete"), None
        raise

    post_wait = _check_post_cut(st_dir, rec_id, part_key, path, st, settle_s, now_fn, log_path)
    if post_wait is not None:
        return post_wait, None
    return None, (probe, chunks, has_captions, captions_error)


def add_recording(
    rec_id: str,
    file_path: Union[str, Path],
    part_id: Optional[str] = None,
    started: Optional[str] = None,
    chunk_seconds: int = CHUNK_SECONDS,
    settle_s: float = WHOLE_WAIT_S,
    now: Optional[datetime.datetime] = None,
    state_dir: Optional[Path] = None,
    log_path: Optional[Path] = None,
    ffmpeg_bin: Optional[str] = None,
    ffprobe_bin: Optional[str] = None,
    add_replaced: bool = False,
) -> Dict[str, Any]:
    """Add one local recording file to an `own` meeting, enforcing R2, R4 and R17.

    `add_replaced` adds bytes an earlier version held; without it they answer `duplicate` with `replaced` true.
    A given `started` also corrects the start of a part already cut, and later versions of the part keep it.
    """
    rec = _rec()
    if not isinstance(chunk_seconds, int) or isinstance(chunk_seconds, bool) or not 1 <= chunk_seconds <= MAX_CHUNK_SECONDS:
        raise ValueError(f"chunk_seconds must be 1 to {MAX_CHUNK_SECONDS}")
    started_iso: Optional[str] = None
    if started is not None:
        try:
            started_iso = rec.rfc3339(rec.parse_rfc3339(started))
        except OverflowError:
            raise ValueError("started timestamp is out of range") from None
    st_dir = Path(os.path.realpath(_validate_path_text(state_dir or rec.default_state_dir())))
    fixed_now = now.astimezone(datetime.timezone.utc) if now is not None else None

    def _clock() -> datetime.datetime:
        return fixed_now if fixed_now is not None else datetime.datetime.now(datetime.timezone.utc)

    if not isinstance(rec_id, str) or not rec.OPAQUE_ID_RE.fullmatch(rec_id):
        rec.append_log_0600(log_path, "add\tinvalid status=refused")
        raise CutRefused("invalid recording id")

    with rec._locked(st_dir):
        early, ready = _prepare_cut_locked(st_dir, rec_id, file_path, part_id, settle_s, _clock, log_path,
                                          add_replaced, started_iso)
    if early is not None:
        return early
    assert ready is not None
    path, part_key, st, digest = ready

    probe_exe = _resolve_tool(ffprobe_bin, "NAVIGATE_FFPROBE", "ffprobe")
    ffmpeg_exe = _resolve_tool(ffmpeg_bin, "NAVIGATE_FFMPEG", "ffmpeg")
    meeting_work = _ensure_tree_0700(st_dir, "work", rec_id)
    staging = _ensure_tree_0700(meeting_work, f".staging-{os.getpid()}-{secrets.token_hex(6)}")
    out_stage = _ensure_tree_0700(staging, "out")
    link_path = staging / f"in-{secrets.token_hex(8)}{_safe_ext(path)}"
    try:
        os.symlink(str(path), str(link_path))
        cut_wait, cut_data = _probe_and_cut(
            st_dir, rec_id, part_key, path, st, link_path, out_stage,
            chunk_seconds, settle_s, _clock, log_path, probe_exe, ffmpeg_exe,
        )
        if cut_wait is not None:
            return cut_wait
        assert cut_data is not None
        probe, chunks, has_captions, captions_error = cut_data

        with rec._locked(st_dir):
            result = _commit_cut_locked(
                st_dir, meeting_work, rec_id, part_key, digest, st, probe, chunks, has_captions, captions_error,
                out_stage, started_iso, rec.rfc3339(_clock()), log_path, part_id is None, add_replaced,
            )
    finally:
        with contextlib.suppress(OSError):
            if link_path.is_symlink() or link_path.exists():
                link_path.unlink()
        if staging.exists():
            with contextlib.suppress(OSError):
                shutil.rmtree(staging)

    if result["status"] == "cut":
        rec.append_log_0600(
            log_path,
            f"add\t{rec_id} part={part_key} v={result['version']} status=cut duration={result['duration_s']} "
            f"chunks={result['chunks']} captions={_captions_word(result)} parts={result['parts_total']}",
        )
    return result


def _captions_word(res: Dict[str, Any]) -> str:
    return "yes" if res.get("has_captions") else "unreadable" if res.get("captions_error") else "no"


def format_add(res: Dict[str, Any]) -> str:
    """Format one opaque status line for `navigate recordings add`."""
    status = res.get("status")
    if status == "wait":
        return f"{res['id']}  wait  {res['reason']}  {res['message']}"
    caps = _captions_word(res)
    if status == "duplicate" and res.get("replaced"):
        return (f"{res['id']}  duplicate  these bytes were replaced by v{res['version']} of part {res['part_id']}; "
                "--add-replaced adds them again")
    if status == "duplicate":
        return (f"{res['id']}  duplicate  {res['part_id']}  v{res['version']}  started={res['started']}  "
                f"chunks={res['chunks']}  captions={caps}")
    was = f"  replaces=v{res['replaced_version']}" if res.get("replaced_version") else ""
    return (
        f"{res['id']}  cut  {res['part_id']}  v{res['version']}{was}  "
        f"started={res['started']}  duration={res['duration_s']}s  chunks={res['chunks']}  captions={caps}  parts={res['parts_total']}"
    )
