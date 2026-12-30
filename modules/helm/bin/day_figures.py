"""The pictures on a finished ship's card (docs/daily-report-v3-2026-12-29.md, part B).

figures() finds or draws at most two for one Course doc: a picture the doc itself shows, a screenshot of its folder's
prototype, its first diagram. chart() reads a goal's numbers, only where its words clearly hold comparable ones.

The page shows each figure as an <img> of a data: address, so nothing in one runs or is fetched. What is read and drawn
is what a repo's doc says, which this code does not trust: a file comes from the doc's own folder by a path with no link
in it, and the prototype's page is loaded from a server that holds that folder's bytes and nothing else (see _serve).
"""
import base64
import contextlib
import hashlib
import json
import os
import re
import secrets
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import helmlib

MOST = 2                        # figures a ship
MAX_BYTES = 90 * 1024           # a picture's own bytes; over that it is left out
REV = 1                         # bump when a picture would come out differently from the same bytes: all are redrawn
KEEP = 30 * 86400               # seconds a cache entry outlives its last use
RETRY = 3600                    # after a Chrome run that hung or wrote nothing, before the same bytes are tried again
SHOT_SIZE = (960, 540)
SHOT_TIMEOUT = 25
MIN_TIMEOUT = 5                 # less than this left before the caller's deadline starts no Chrome
BLANK_SCALE = 0.25              # the blank probe's device scale: 240x135 decodes fast without an image library
BLANK_EDGES = 0.01              # a probe with fewer of its pixels on an edge than this shows next to nothing
PROTO_FILES, PROTO_BYTES = 200, 8 * 1024 * 1024
DIAGRAMS = 4                    # fences tried for the first that draws
RASTERS = (".png", ".jpg", ".jpeg", ".webp")   # what the page shows (board.js, IMG_RE)
SVG_READ = 1024 * 1024          # read this much of an svg: cleaning drops comments, so it may come in under MAX_BYTES
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml",
         ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
         ".woff2": "font/woff2"}
# an image line: the picture alone on its line, with or without a title
IMAGE_LINE = re.compile(r'^!\[(?P<alt>.*?)\]\(\s*<?(?P<path>[^)<>\s]+)>?(?:\s+"[^"]*")?\s*\)$')
ENTRY = re.compile(r"^[0-9a-f]{64}\.json(?:\..*\.tmp)?$")


class _Passing(Exception):
    """Nothing was drawn for a reason that may be gone next time: keep no entry."""


_KEEL = []


def _keel():
    """keel as a module (helm_render's _keel, under its name, so one load serves both), or None."""
    if not _KEEL:
        p = helmlib.peer("keel")
        try:
            _KEEL.append(helmlib._common().load_source("keel_board", str(p)) if p else None)
        except Exception:   # cq: broad-except no keel is no diagram and no svg, never a stop
            _KEEL.append(None)
    return _KEEL[0]


# --- the cache -------------------------------------------------------------------------------------------------------

def _cache_dir(top):
    """Where TOP's pictures are kept: helm's cache, or for a guarded checkout its own .git (helmlib.fenced_dir), since
    the shared cache is open to any session. None for a guarded worktree, whose .git is a file: it keeps none."""
    if helmlib.guarded(str(top)):
        home = helmlib.fenced_dir(top)
        return home / "helm-figures" if home is not None else None
    return helmlib.cache_root() / "day-figures"


def _prune(d):
    with contextlib.suppress(OSError):
        for e in os.scandir(d):
            if ENTRY.match(e.name):
                with contextlib.suppress(OSError):
                    if time.time() - e.stat(follow_symlinks=False).st_mtime > KEEP:
                        os.unlink(e.path)


def _store(path, rec):
    """REC at PATH, whole or not at all, readable by its owner alone (mkstemp's 0600)."""
    tmp = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rec, f)
        os.replace(tmp, path)
    except OSError:   # cq: silent-handler an entry not kept is drawn again
        if tmp:
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def _kept(path):
    """(True, what PATH keeps) where it still answers, else (False, None)."""
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
        if "failed" in rec:
            return time.time() - rec["failed"] < RETRY, None
        got = None if rec.get("none") else (rec["mime"], base64.b64decode(rec["b64"]), rec["w"], rec["h"])
    except (OSError, ValueError, KeyError, TypeError):
        return False, None
    with contextlib.suppress(OSError):
        os.utime(path)   # in use: _prune counts from here
    return True, got


def _cached(cache, parts, draw):
    """DRAW's (mime, bytes, w, h) or None, kept under the sha of PARTS (bytes: what is drawn and how)."""
    h = hashlib.sha256()
    for p in (b"%d" % REV,) + tuple(parts):
        h.update(b"%d:" % len(p))   # the length first: no two lists of parts spell one run of bytes
        h.update(p)
    path = cache / (h.hexdigest() + ".json") if cache is not None else None
    if path is not None:
        found, got = _kept(path)
        if found:
            return got
    try:
        got = draw()
    except _Passing:
        return None
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print("day-figures: nothing drawn: %s" % e, file=sys.stderr)
        rec = {"failed": time.time()}
        got = None
    else:
        rec = {"none": True} if got is None else {
            "mime": got[0], "b64": base64.b64encode(got[1]).decode("ascii"), "w": got[2], "h": got[3]}
    if path is not None:
        _store(path, rec)
    return got


# --- reading the doc's folder ----------------------------------------------------------------------------------------

def _plain_path(top, parts):
    """TOP/PARTS where no step below TOP is a link, or None. TOP itself may be reached through one."""
    p = str(top)
    for part in parts:
        if part in ("", ".", ".."):
            return None
        p = os.path.join(p, part)
        if os.path.islink(p):
            return None
    return p


def _read(path, most):
    """The bytes of regular file PATH, never through a link, or None: absent, another kind, or longer than MOST."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            return None
        data = f.read(most + 1)
    return data if len(data) <= most else None


def _within(base, folder, target):
    """TARGET, written in a doc at BASE (parts), as parts below the checkout; None unless it lands inside FOLDER."""
    if "://" in target or target.startswith(("/", "#", "data:")):
        return None
    out = list(base)
    for part in urllib.parse.unquote(target.split("#")[0].split("?")[0]).split("/"):
        if part == "..":
            if not out:
                return None
            out.pop()
        elif part not in ("", "."):
            out.append(part)
    return out if len(out) > len(folder) and out[:len(folder)] == folder else None


# --- a picture the doc shows -----------------------------------------------------------------------------------------

def _raster(data):
    """(mime, w, h) of a PNG, GIF, JPEG or WebP read from its own header, or None."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            return ("image/png",) + struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return ("image/gif",) + struct.unpack("<HH", data[6:10])
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            kind = data[12:16]
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return ("image/webp", w & 0x3FFF, h & 0x3FFF)
            if kind == b"VP8L":
                bits = struct.unpack("<I", data[21:25])[0]
                return ("image/webp", (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1)
            if kind == b"VP8X" and len(data) >= 30:
                return ("image/webp", int.from_bytes(data[24:27], "little") + 1,
                        int.from_bytes(data[27:30], "little") + 1)
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data) and data[i] == 0xFF:
                marker = data[i + 1]
                if marker == 0xFF:   # fill
                    i += 1
                    continue
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return ("image/jpeg", w, h)
                i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    except (struct.error, IndexError):
        return None
    return None


def _svg(data):
    """(bytes, w, h) of an SVG cleaned by keel's safe_svg and given its own size, or None."""
    k = _keel()
    if k is None:
        return None
    svg = k.safe_svg(data.decode("utf-8", errors="replace"), "")
    if not svg:
        return None
    head = svg.split(">", 1)[0]
    size = [re.search(r'\s%s="([\d.]+)(?:px)?"' % a, head) for a in ("width", "height")]
    if all(size):
        w, h = (int(round(float(m.group(1)))) for m in size)
    else:   # sized by its viewBox alone, an <img> would show it at 300x150
        svg, box = k.svg_sized(svg)
        if not box:
            return None
        w, h = box
    return (svg.encode("utf-8"), w, h) if w > 0 and h > 0 else None


def _picture(path, hides):
    """(mime, bytes, w, h) of the picture file at PATH, or None: another kind, unreadable, over MAX_BYTES or an svg whose
    source HIDES."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".svg":
        data = _read(path, SVG_READ)
        got = _svg(data) if data and not hides(data.decode("utf-8", errors="replace")) else None
        got = ("image/svg+xml",) + got if got else None
    elif ext in RASTERS:
        data = _read(path, MAX_BYTES)
        kind = _raster(data) if data else None
        got = (kind[0], data, kind[1], kind[2]) if kind and kind[1] and kind[2] else None
    else:
        got = None
    return got if got and len(got[1]) <= MAX_BYTES else None


def _image(top, base, folder, lines, fence, hides):
    """(mime, bytes, w, h, alt) of the first image line that shows a usable file of the doc's folder, or None."""
    for line, inside in zip(lines, fence):
        m = None if inside or hides(line) else IMAGE_LINE.match(line.strip())
        parts = _within(base, folder, m.group("path")) if m else None
        path = _plain_path(top, parts) if parts else None
        got = _picture(path, hides) if path else None
        if got:
            return got + (m.group("alt"),)
    return None


# --- the prototype's screenshot --------------------------------------------------------------------------------------

def _proto_files(root):
    """{path below ROOT: bytes} of its plain files, or None: no index.html, or more than a shot reads."""
    files, total, todo = {}, 0, [("", root)]
    while todo:
        rel, d = todo.pop()
        with os.scandir(d) as entries:
            for e in entries:
                name = rel + e.name
                if e.is_dir(follow_symlinks=False):
                    todo.append((name + "/", e.path))
                elif e.is_file(follow_symlinks=False):
                    data = _read(e.path, PROTO_BYTES - total)
                    if data is None or len(files) >= PROTO_FILES:
                        return None
                    files[name] = data
                    total += len(data)
    return files if "index.html" in files else None


@contextlib.contextmanager
def _serve(files):
    """(the proxy's port, the page's host) of a server holding FILES and nothing else.

    Chrome is given it as its only proxy, so every request the page makes ends here: another host, or another port of
    this machine, gets a 404 and nothing leaves it. An http page may load no file: address either, so the picture holds
    nothing from outside the folder. Loaded as a file:, `<img src="../../x">` or an iframe of any path would render."""
    host = secrets.token_hex(8) + ".invalid"   # named per run: another process that finds the port is told nothing

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            name = urllib.parse.unquote(u.path).lstrip("/")
            data = files.get(name) if u.netloc == host else None
            if data is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(os.path.splitext(name)[1].lower(), "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        # a page asks for all its scripts at once; past the default backlog of 5 one is refused and the shot shows a
        # script error (seen on a busy Mac)
        request_queue_size = 128

        def handle_error(self, request, client_address):
            pass   # Chrome drops connections as it exits

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        yield server.server_address[1], host
    finally:
        server.shutdown()
        server.server_close()


def _chrome(chrome, args, timeout):
    """One headless Chrome, its whole process group killed when TIMEOUT runs out or the caller is cut short: killing
    Chrome alone leaves its renderers running. No --user-data-dir, as keel's chrome_run (a fresh one hung a Mac)."""
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--use-mock-keychain",
           "--disable-background-networking", "--disable-component-update", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]
    cmd += ["--no-sandbox"] if sys.platform.startswith("linux") else []
    p = subprocess.Popen(cmd + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        p.wait(timeout)
    finally:
        if p.poll() is None:
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(5)


def _png_rows(data):
    """(bytes a pixel, [each row's raw bytes]) of an 8-bit RGB or RGBA PNG, as Chrome writes a screenshot."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    i, idat, head = 8, [], None
    while i + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + n]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        i += 12 + n
    if not head or head[2] != 8 or head[3] not in (2, 6) or head[6]:
        raise ValueError("a PNG of another kind")
    w, h, bpp = head[0], head[1], 3 if head[3] == 2 else 4
    raw, stride = zlib.decompress(b"".join(idat)), w * bpp
    rows, prev = [], bytearray(stride)
    for y in range(h):
        at = y * (stride + 1)
        row = bytearray(raw[at + 1:at + 1 + stride])
        _unfilter(raw[at], row, prev, bpp)
        rows.append(bytes(row))
        prev = row
    return bpp, rows


def _unfilter(kind, row, prev, bpp):
    """Undo PNG filter KIND on ROW in place, PREV being the row above it."""
    if not kind:
        return
    for x in range(len(row)):
        a = row[x - bpp] if x >= bpp else 0
        b = prev[x]
        if kind == 1:
            pred = a
        elif kind == 2:
            pred = b
        elif kind == 3:
            pred = (a + b) >> 1
        else:
            c = prev[x - bpp] if x >= bpp else 0
            pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
        row[x] = (row[x] + pred) & 255


def _nearly_blank(png):
    """Next to nothing is drawn: few pixels differ sharply from their left neighbour. Text and borders make edges; a
    background, a gradient and a plain bar or sidebar make none, however many colours they hold (2026-12-29: empty
    states measured 0.002 to 0.007, a title and two lines of text 0.015, the repo's prototypes 0.08 and more)."""
    bpp, rows = _png_rows(png)
    edges = total = 0
    for r in rows:
        total += len(r) // bpp
        edges += sum(1 for i in range(bpp, len(r), bpp)
                     if abs(r[i] - r[i - bpp]) + abs(r[i + 1] - r[i - bpp + 1]) + abs(r[i + 2] - r[i - bpp + 2]) > 24)
    return edges < BLANK_EDGES * total or not total


def _shoot(chrome, files, deadline):
    """The page FILES' index.html opens on, as (mime, bytes, w, h); None when it shows next to nothing or weighs too
    much."""
    w, h = SHOT_SIZE
    with _serve(files) as (port, host), tempfile.TemporaryDirectory(prefix="day-figures-") as work:
        def shot(name, scale):
            left = SHOT_TIMEOUT if deadline is None else min(SHOT_TIMEOUT, deadline - time.time())
            if left < MIN_TIMEOUT:
                raise _Passing()
            out = os.path.join(work, name)   # Chrome picks the format by the name's ending
            try:
                _chrome(chrome, ["--proxy-server=http://127.0.0.1:%d" % port, "--proxy-bypass-list=<-loopback>",
                                 "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                                 "--window-size=%d,%d" % (w, h), "--force-device-scale-factor=%s" % scale,
                                 "--virtual-time-budget=5000", "--screenshot=" + out, "http://%s/index.html" % host],
                        left)
            except subprocess.TimeoutExpired:
                if left < SHOT_TIMEOUT:   # the caller's budget cut it short: that says nothing about the page
                    raise _Passing()
                raise
            data = _read(out, 16 * 1024 * 1024)
            if not data:
                raise ValueError("headless Chrome wrote no screenshot")
            return data

        if _nearly_blank(shot("probe.png", BLANK_SCALE)):
            return None
        data = shot("shot.webp", 1)
    kind = _raster(data)   # an older headless shell may write PNG whatever the name says
    if not kind:
        raise ValueError("the screenshot is no picture")
    return (kind[0], data, kind[1], kind[2]) if len(data) <= MAX_BYTES else None


def _shot(top, folder, cache, deadline, hides):
    root = _plain_path(top, folder + ["prototype"])
    if not root or not os.path.isdir(root):
        return None
    files = _proto_files(root)
    if files is None or any(hides(n + "\n" + b.decode("utf-8", errors="replace")) for n, b in files.items()):
        return None

    def draw():
        k = _keel()
        chrome = k.chrome_path() if k is not None else None
        if not chrome:
            raise _Passing()
        return _shoot(chrome, files, deadline)

    parts = [b"shot", repr((SHOT_SIZE, BLANK_SCALE, BLANK_EDGES, MAX_BYTES)).encode()]
    for name in sorted(files):
        parts += [name.encode("utf-8", errors="surrogateescape"), files[name]]
    return _cached(cache, parts, draw)


# --- the doc's diagram -----------------------------------------------------------------------------------------------

def _white(svg):
    """(mime, bytes, w, h) of keel's drawing of a diagram, on white, or None."""
    head, rest = svg.split(">", 1)
    size = [re.search(r'\s%s="([\d.]+)"' % a, head) for a in ("width", "height")]
    if not all(size):
        return None
    if " style=" not in head:   # Mermaid draws on nothing: its dark words would vanish on a dark card
        head += ' style="background:#fff"'
    data = (head + ">" + rest).encode("utf-8")
    w, h = (int(round(float(m.group(1)))) for m in size)
    return ("image/svg+xml", data, w, h) if len(data) <= MAX_BYTES else None


def _diagram(lines, cache, deadline, hides):
    """The first mermaid fence that draws, light, or None. keel draws them (mermaid_svgs, its own cache and Chrome), all the
    candidates in one run: one fence alone that Mermaid refuses reads there as a run that failed, which holds every
    diagram on the host off for ten minutes."""
    k = _keel()
    if k is None:
        return None
    srcs = [t for t in (k.mermaid_text(src) for _, src in k.mermaid_fences(lines)[:DIAGRAMS]) if t and not hides(t)]
    if not srcs:
        return None

    def draw():
        # keel keeps DEPLOY_MIN of a deadline back for a page's deploy; here the whole of it is the drawing's
        late = None if deadline is None else deadline + getattr(k, "DEPLOY_MIN", 0)
        got, later = k.mermaid_svgs(srcs, deadline=late)
        first = next((t for t in srcs if t in got), None)
        if later and first != srcs[0]:
            raise _Passing()   # one before it may draw next time; keel keeps a fence Mermaid refuses, and backs off a failed Chrome
        return _white(got[first][0]) if first else None

    return _cached(cache, [b"diagram", getattr(k, "MERMAID_SHA256", "").encode()] + [t.encode("utf-8") for t in srcs], draw)


# --- the two calls ---------------------------------------------------------------------------------------------------

def figures(top, rel, text, url=None, deadline=None, hides=lambda _text: False):
    """At most two pictures of the doc at TOP/REL, whose words are TEXT: [{kind, src, caption, url, w, h}].

    DEADLINE (time.time()) bounds the drawing: no Chrome starts with less than a few seconds left. HIDES(text): whether a
    source says what the page may not, which leaves it out; a raster's pixels are not read. Never raises."""
    try:
        parts = str(rel).split("/")
        if str(rel).startswith("/") or ".." in parts or not parts[-1].endswith(".md"):
            return []
        base = [p for p in parts[:-1] if p not in ("", ".")]
        folder = base + [parts[-1][:-3]]
        lines = str(text or "").split("\n")
        fence = helmlib._common().fenced(lines)
        cache = _cache_dir(Path(top))
        if cache is not None:
            _prune(cache)
    except Exception as e:   # cq: broad-except a card without pictures, never a report that fails
        print("day-figures: %s: %s" % (rel, e), file=sys.stderr)
        return []
    out = []
    sources = (("image", "Picture", lambda: _image(top, base, folder, lines, fence, hides)),
               ("shot", "Prototype", lambda: _shot(top, folder, cache, deadline, hides)),
               ("diagram", "How it works", lambda: _diagram(lines, cache, deadline, hides)))
    for kind, plainly, source in sources:
        if len(out) >= MOST:
            break
        try:
            got = source()
            if got:
                alt = re.sub(r"\s+", " ", re.sub(r"[*`]", "", got[4] if len(got) > 4 else "")).strip()
                out.append({"kind": kind, "src": "data:%s;base64,%s" % (got[0], base64.b64encode(got[1]).decode("ascii")),
                            "caption": helmlib.clip(alt, 120) or plainly, "url": url, "w": got[2], "h": got[3]})
        except Exception as e:   # cq: broad-except one source that fails costs itself
            print("day-figures: %s: no %s: %s" % (rel, kind, e), file=sys.stderr)
    return out


# A goal cell holds a comparable number when it IS one: an optional bound, the number (of M), a unit, then words that add
# no second number and no second subject. "19 for H, 5 for the old design" is two answers; a wrong bar is worse than none.
_BOUND = (r"(?:≤|≥|<=|>=|<|>|~|≈|(?:under|over|below|above|at most|at least|up to|about|around|exactly|only|within|"
          r"no more than|no less than|fewer than|less than|more than)\b)")
_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_QUANTITY = re.compile(r"^(?:%s\s*)?(?P<money>\$)?(?P<n>%s)(?P<pct>\s*%%)?(?:\s+of\s+(?P<of>%s)(?![\w.,-]*\d))?"
                       % (_BOUND, _NUM, _NUM), re.I)
_DATE = re.compile(r"\b(?:(?:on|in|at|since|by|as of)\s+)?\d{4}-(?:\d{2}-\d{2}|W\d{2})\b", re.I)
# what follows the number must not bring a second subject or number, or turn its meaning round
_SECOND = re.compile(r"\d|[→—–?…\[\]();]|->|\s-\s|\b(?:for|and|or|vs|versus|to|but|except|unless|not|then|while|plus|minus|if|"
                     r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half|twice|none|zero)\b", re.I)
# a word that starts a clause, so it is no unit
_CLAUSE = frozenset("a an the per each every of on in at by from with without for than since until across once after "
                    "before when while via as so is are was were stand stands "
                    "hourly daily nightly weekly monthly quarterly yearly".split())
_TIMES = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9, "bn": 1e9}
_TIMES_WORD = re.compile(r"^\s*(?:k|m|mn|mm|b|bn|thousands?|millions?|billions?)\b", re.I)
# "3 a day" and "10 a week" are two scales: what a number is counted over
_OVER = re.compile(r"(?:\b(?:an?|per|each|every)\s+|/\s*)([A-Za-z]+)|\b(hour|dai|night|week|month|quarter|year)ly\b", re.I)
_UNITS = {"h": "hour", "hr": "hour", "hrs": "hour", "min": "minute", "mins": "minute", "sec": "second", "s": "second",
          "d": "day", "wk": "week", "pt": "point", "pts": "point"}


def _claim(words):
    """WORDS as the one claim a number may head: no marks, no bracketed asides, no dates, nothing past a colon."""
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", str(words or ""))
    s = re.sub(r"\s+", " ", re.sub(r"[*`]", "", s))
    cuts = 1
    while cuts:   # a bracket explains its number; nested ones go inside out
        s, cuts = re.subn(r"\([^()]*\)", " ", s)
    s = re.sub(r"\s+", " ", _DATE.sub("", s)).strip()
    return s.split(": ", 1)[0].strip()   # "14: 16 limit moves and …": what follows the colon spells the number out


def _quantity(words):
    """(number, unit, "of M" or "", what it is counted over or "") where WORDS are one quantity, else None."""
    s = _claim(words)
    m = _QUANTITY.match(s)
    if not m:
        return None
    rest, unit, times = s[m.end():], "", 1
    big = re.match(r"(k|K|M|B|bn)(?![A-Za-z])", rest)   # "10k", "$1.2M"
    if big:
        times, rest = _TIMES[big.group(1)], rest[big.end():]
    if _TIMES_WORD.match(rest):   # "$3 million", "$5m": a size this does not read, never a unit
        return None
    stuck = re.match(r"([A-Za-z×]+)(?=$|[\s,.])", rest)   # "6h", "2x"
    if stuck:
        unit, rest = stuck.group(1), rest[stuck.end():]
    elif rest and rest[0] not in " ,.;":
        return None   # "3-4", "1/2", "5+"
    rest = re.sub(r"^\s*or (?:more|fewer|less)\b", "", rest).strip(" .")
    if _SECOND.search(rest):
        return None
    if m.group("money") or m.group("pct"):
        unit = "$" if m.group("money") else "%"
    elif not unit and not m.group("of"):
        word = re.match(r"([A-Za-z][A-Za-z/-]*)(?=$|[\s,.])", rest)
        if word and word.group(1).lower() not in _CLAUSE:
            unit = word.group(1)
    n = round(float(m.group("n").replace(",", "")) * times, 6)
    over = _OVER.search(rest)
    over = _unit_key(over.group(1) or {"dai": "day"}.get(over.group(2).lower(), over.group(2))) if over else ""
    of = "of " + m.group("of").replace(",", "") if m.group("of") else ""
    return (int(n) if n.is_integer() else n), unit, of, over


def _unit_key(unit):
    u = unit.lower()
    return _UNITS.get(u) or (u[:-1] if len(u) > 2 and u.endswith("s") else u)


def _agree(quantities):
    """The unit every one of QUANTITIES is counted in ("" when they name none), or None when they differ."""
    ofs = {q[2] for q in quantities if q[2]}
    units = {_unit_key(q[1]) for q in quantities if q[1]}
    if len(ofs) > 1 or len(units) > 1 or (ofs and units) or len({q[3] for q in quantities if q[3] and q[0]}) > 1:
        return None
    # a share, money or a part of a whole says so on every side; only nought is the same without it
    if (ofs or units & {"%", "$"}) and any(q[0] and not q[1] and not q[2] for q in quantities):
        return None
    return next(iter(ofs), None) or next((q[1] for q in quantities if q[1]), "")


def chart(goal):
    """{was, target, landed, unit} where GOAL's {metric, today, target, measured} words clearly hold comparable
    numbers, else None. `landed` is None until a measurement says one in the same unit. Never raises."""
    try:
        was, target = _quantity(goal.get("today")), _quantity(goal.get("target"))
        if not was or not target or was[0] == target[0]:
            return None
        unit = _agree([was, target])
        if unit is None:
            return None
        landed = _quantity(goal.get("measured"))
        both = _agree([was, target, landed]) if landed else None
        return {"was": was[0], "target": target[0], "landed": None if both is None else landed[0],
                "unit": unit if both is None else both}
    except Exception:   # cq: broad-except a goal that will not read is shown as its words
        return None
