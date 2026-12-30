"""day_figures' cases, run by test_day_figures.sh: fixture docs in a checkout under T, a stand-in Chrome that fetches the
page through the module's server and writes what the page's words ask for, and a stand-in for keel's drawing.
    python3 day_figures_cases.py <T> <helm/bin>"""
import base64
import contextlib
import io
import json
import os
import random
import shutil
import stat
import struct
import sys
import time
import types
import zlib

T, B = sys.argv[1], sys.argv[2]
ROOT = os.path.abspath(os.path.join(B, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "modules", "regatta", "tests"))
import own_config  # noqa: E402

own_config.own(T, "test_day_figures.sh")   # before any write: the caller's config dir and HOME are under the suite's own T
sys.path.insert(0, B)
import day_figures as F  # noqa: E402

fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   " + label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def w(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data.encode("utf-8") if isinstance(data, str) else data)
    return path


def png(width, height, pixel, filters=(0,)):
    """An RGB PNG of PIXEL(x, y) -> (r, g, b), each row under the next of FILTERS."""
    raw, prev = bytearray(), bytearray(width * 3)
    for y in range(height):
        row = bytearray(v for x in range(width) for v in pixel(x, y))
        kind = filters[y % len(filters)]
        raw.append(kind)
        for i, v in enumerate(row):
            a = row[i - 3] if i >= 3 else 0
            b = prev[i]
            c = prev[i - 3] if i >= 3 else 0
            p = a + b - c
            paeth = a if abs(p - a) <= abs(p - b) and abs(p - a) <= abs(p - c) else b if abs(p - b) <= abs(p - c) else c
            raw.append((v - (0, a, b, (a + b) // 2, paeth)[kind]) & 255)
        prev = row

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def decoded(src):
    mime, b64 = src[len("data:"):].split(";base64,")
    return mime, base64.b64decode(b64)


# --- the stand-ins ---------------------------------------------------------------------------------------------------

CHROME = os.path.join(T, "bin", "chrome-stand-in")
LOG = os.path.join(T, "chrome.log")      # one JSON line a run
CHILD = os.path.join(T, "chrome.child")  # a hung run's own child, to see that it dies with it
STUB = '''#!%s
import json, os, re, struct, subprocess, sys, time, urllib.parse, zlib
from http.client import HTTPConnection
args = sys.argv[1:]
opt = dict(a.split("=", 1) for a in args if a.startswith("--") and "=" in a)
url, out = args[-1], opt["--screenshot"]
port = int(opt["--proxy-server"].rsplit(":", 1)[1])


def ask(method, what):
    c = HTTPConnection("127.0.0.1", port, timeout=20)
    c.request(method, what)
    r = c.getresponse()
    return r.status, r.read(), r.getheader("Content-Type")


status, page, _ = ask("GET", url)
page = page.decode("utf-8", errors="replace")
seen = {}
for ref in re.findall(r'data-ask="([^"]*)"', page):
    got = ask("GET", urllib.parse.urljoin(url, ref))
    seen[ref] = [got[0], got[2] if got[0] == 200 else None]
if "data-ask" in page:
    seen["CONNECT"] = ask("CONNECT", "elsewhere.invalid:443")[0]
with open(%r, "a") as f:
    f.write(json.dumps({"args": args, "name": os.path.basename(out), "status": status, "seen": seen}) + "\\n")
if "HANG" in page:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    open(%r, "w").write(str(child.pid))
    time.sleep(120)
if "CRASH" in page:
    sys.exit(1)
width, height = (int(n) for n in opt["--window-size"].split(","))
scale = float(opt["--force-device-scale-factor"])
width, height = int(width * scale), int(height * scale)
if out.endswith(".png"):   # the blank probe: stripes, or for a page that says BLANK one bar on a ground
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    dark, light = b"\\x20\\x20\\x20", b"\\xf0\\xf0\\xf0"
    row = light * width if "BLANK" in page else ((dark * 4 + light * 4) * width)[:width * 3]
    raw = (b"\\x00" + dark * width) * 8 + (b"\\x00" + row) * (height - 8)
    data = (b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
else:
    body = bytes(4) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    body = b"WEBPVP8X" + struct.pack("<I", 10) + body + bytes(100 * 1024 if "HUGE" in page else 300)
    data = b"RIFF" + struct.pack("<I", len(body)) + body
open(out, "wb").write(data)
''' % (sys.executable, LOG, CHILD)
w(CHROME, STUB)
os.chmod(CHROME, 0o700)


def runs():
    try:
        with open(LOG, encoding="utf-8") as f:
            return [json.loads(line) for line in f]
    except OSError:
        return []


REAL = F._keel()
check(REAL is not None and hasattr(REAL, "safe_svg"), True, "keel loads beside helm")
DRAWN = []   # (the fence's text, the deadline) of each one asked of mermaid_svgs
CALLS = []   # how many each call asked


def mermaid_svgs(sources, deadline=None):
    out, missed = {}, 0
    CALLS.append(len(sources))
    for src in sources:
        DRAWN.append((src, deadline))
        if "REFUSED" in src:
            continue
        if "LATER" in src:
            missed += 1
            continue
        words = "x" * (100 * 1024) if "HEAVY" in src else src.split()[-1]
        light = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 100" width="300" height="100"><text>%s</text></svg>'
        out[src] = (light % words, light % "dark")
    return out, missed


STAND = types.SimpleNamespace(chrome_path=lambda: CHROME, safe_svg=REAL.safe_svg, svg_sized=REAL.svg_sized,
                              mermaid_fences=REAL.mermaid_fences, mermaid_text=REAL.mermaid_text,
                              mermaid_svgs=mermaid_svgs, MERMAID_SHA256="pin", DEPLOY_MIN=6)
F._KEEL[:] = [STAND]

TOP = os.path.join(T, "checkout")
CACHE = os.path.join(os.environ["PLAN_CACHE_DIR"], "day-figures")


def doc(name, text="", top=TOP):
    rel = "docs/%s.md" % name
    w(os.path.join(top, rel), text)
    return rel, os.path.join(top, "docs", name)


def figures(rel, text, top=TOP, **kw):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        got = F.figures(top, rel, text, **kw)
    return got


def kinds(got):
    return [f["kind"] for f in got]


def fence(word):
    return "```mermaid\nflowchart LR\n  a --> %s\n```\n" % word


SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360"><script>alert(1)</script>'
       '<rect width="640" height="360" onclick="x()"/><image href="https://example.invalid/p.png"/></svg>')

# --- a picture the doc shows -----------------------------------------------------------------------------------------
print("a picture the doc shows")
rel, d = doc("pictured-2026-01-02")
w(os.path.join(d, "system.svg"), SVG)
text = '# T\n\n![The **loop**: who writes](pictured-2026-01-02/system.svg "title")\n'
got = figures(rel, text, url="https://example.invalid/doc")
check(kinds(got), ["image"], "an image line naming a file of the doc's folder")
f = got[0]
check((f["caption"], f["url"], f["w"], f["h"]), ("The loop: who writes", "https://example.invalid/doc", 640, 360),
      "its caption is the alt text, its url the caller's, its size the viewBox's")
mime, data = decoded(f["src"])
check((mime, b"<script" in data, b"onclick" in data, b"https://example" in data, b'width="640"' in data),
      ("image/svg+xml", False, False, False, True), "the svg is cleaned and given its size")
check(figures(rel, text)[0]["url"], None, "no url passed is null")

w(os.path.join(d, "shot one.png"), png(7, 5, lambda x, y: (x, y, 9)))
got = figures(rel, "![](pictured-2026-01-02/shot%20one.png)\n")
check((got[0]["caption"], got[0]["w"], got[0]["h"], decoded(got[0]["src"])[0]), ("Picture", 7, 5, "image/png"),
      "a raster is read by its header; with no alt the caption says what it is")
w(os.path.join(d, "not-a.png"), "plain words")
check(figures(rel, "![x](pictured-2026-01-02/not-a.png)"), [], "a name that says png over other bytes shows nothing")

jpeg = (b"\xff\xd8\xff\xe0" + struct.pack(">H", 4) + b"\x00\x00" + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, 30, 40)
        + bytes(12))
webp = b"RIFF" + bytes(4) + b"WEBPVP8 " + bytes(10) + struct.pack("<HH", 40, 30) + bytes(4)
lossless = b"RIFF" + bytes(4) + b"WEBPVP8L" + bytes(4) + b"\x2f" + struct.pack("<I", 39 | 29 << 14) + bytes(4)
check([F._raster(x) for x in (jpeg, webp, lossless, b"GIF89a" + struct.pack("<HH", 40, 30), b"GIF89a")],
      [("image/jpeg", 40, 30), ("image/webp", 40, 30), ("image/webp", 40, 30), ("image/gif", 40, 30), None],
      "jpeg, webp (lossy and lossless) and gif sizes; a truncated header is no picture")

big = w(os.path.join(d, "big.svg"), SVG.replace("</svg>", "<text>%s</text></svg>" % ("y" * F.MAX_BYTES)))
got = figures(rel, "![big](pictured-2026-01-02/big.svg)\n![next](pictured-2026-01-02/system.svg)\n")
check([x["caption"] for x in got], ["next"], "a picture over the cap is left out and the next line's is taken")
w(os.path.join(d, "big.png"), png(1, 1, lambda x, y: (0, 0, 0)) + bytes(F.MAX_BYTES))
check(figures(rel, "![b](pictured-2026-01-02/big.png)"), [], "a raster over the cap too")

w(os.path.join(TOP, "docs", "outside.svg"), SVG)
w(os.path.join(TOP, "docs", "pictured-2026-01-02-more", "a.svg"), SVG)
for target, label in (("outside.svg", "beside the doc, not in its folder"),
                      ("pictured-2026-01-02/../outside.svg", "back out of the folder"),
                      ("pictured-2026-01-02/%2e%2e/outside.svg", "back out, percent-encoded"),
                      ("pictured-2026-01-02-more/a.svg", "a folder whose name only starts alike"),
                      (os.path.join(d, "system.svg"), "an absolute path"),
                      ("https://example.invalid/a.svg", "an address"),
                      ("../../../etc/a.svg", "above the checkout")):
    check(figures(rel, "![a](%s)" % target), [], "not shown: " + label)
check(figures(rel, "```\n![a](pictured-2026-01-02/system.svg)\n```\n"), [], "not shown: an image line inside a fence")
check(figures(rel, "see ![a](pictured-2026-01-02/system.svg) here"), [], "not shown: a picture inside a sentence")

print("links out of the folder")
secret = w(os.path.join(T, "elsewhere", "secret.svg"), SVG)
os.symlink(secret, os.path.join(d, "linked.svg"))
os.symlink(os.path.dirname(secret), os.path.join(d, "linked-dir"))
os.symlink(os.path.join(d, "system.svg"), os.path.join(d, "inner.svg"))
for target in ("linked.svg", "linked-dir/secret.svg", "inner.svg"):
    check(figures(rel, "![a](pictured-2026-01-02/%s)" % target), [], "a link is not followed: " + target)
rel2, d2 = doc("linked-2026-01-02")
w(os.path.join(T, "elsewhere", "folder", "system.svg"), SVG)
w(os.path.join(T, "elsewhere", "folder", "prototype", "index.html"), "<p>elsewhere")
os.symlink(os.path.join(T, "elsewhere", "folder"), d2)
before = len(runs())
check((figures(rel2, "![a](linked-2026-01-02/system.svg)"), len(runs()) - before), ([], 0),
      "a doc folder that is a link shows nothing and starts no Chrome")

# --- the prototype ---------------------------------------------------------------------------------------------------
print("the prototype's screenshot")
rel, d = doc("proto-2026-01-02")
proto = os.path.join(d, "prototype")
asks = ["app.js", "sub/tokens.css", "missing.js", "linked.js", "../../outside.svg", "%2e%2e/%2e%2e/outside.svg",
        "http://elsewhere.invalid/app.js", "http://127.0.0.1:9/app.js"]
w(os.path.join(proto, "index.html"), "<p>A board</p>" + "".join('<i data-ask="%s"></i>' % a for a in asks))
w(os.path.join(proto, "app.js"), "var a = 1")
w(os.path.join(proto, "sub", "tokens.css"), "p {}")
os.symlink(secret, os.path.join(proto, "linked.js"))
before = len(runs())
got = figures(rel, "# Proto")
check(kinds(got), ["shot"], "a prototype gives a screenshot")
check((got[0]["caption"], got[0]["w"], got[0]["h"], decoded(got[0]["src"])[0]), ("Prototype", 960, 540, "image/webp"),
      "960 by 540, WebP")
made = runs()[before:]
check([r["name"] for r in made], ["probe.png", "shot.webp"], "two runs: the blank probe, then the picture")
check([a for a in ("--use-mock-keychain", "--headless=new", "--proxy-bypass-list=<-loopback>") if a not in made[0]["args"]],
      [], "headless, with the mock keychain, and localhost goes through the proxy too")
check(any(a.startswith("--user-data-dir") or a.startswith("file:") or a == "--allow-file-access-from-files"
          for r in made for a in r["args"]), False, "no profile dir, no file: page")
seen = made[0]["seen"]
check((made[0]["status"], seen["app.js"][0], seen["sub/tokens.css"]), (200, 200, [200, "text/css; charset=utf-8"]),
      "the page and its own files are served, typed")
check([seen[a][0] for a in asks[2:]], [404] * 6, "a missing file, a link, a path out and every other host are not")
check(seen["CONNECT"] >= 400, True, "no tunnel out")

before = len(runs())
again = figures(rel, "# Proto")
check((again == got, len(runs()) - before), (True, 0), "the second pass starts no Chrome")
entries = os.listdir(CACHE)
check((stat.S_IMODE(os.stat(CACHE).st_mode), sorted({stat.S_IMODE(os.stat(os.path.join(CACHE, e)).st_mode) for e in entries}),
       [e for e in entries if not F.ENTRY.match(e)]), (0o700, [0o600], []), "the cache is its owner's alone, no half files")
w(os.path.join(proto, "app.js"), "var a = 2")
before = len(runs())
figures(rel, "# Proto")
check(len(runs()) - before, 2, "a changed byte in the folder is drawn again")


def proto_case(word, label):
    rel, d = doc("%s-2026-01-02" % word.lower())
    w(os.path.join(d, "prototype", "index.html"), "<p>%s</p>" % word)
    before = len(runs())
    first = figures(rel, "#")
    ran = [r["name"] for r in runs()[before:]]
    second = figures(rel, "#")
    check((first, second, ran, len(runs()) - before - len(ran)), ([], [], label[1], 0), label[0])
    return rel


proto_case("BLANK", ("a nearly blank page is dropped after the probe, and not drawn again", ["probe.png"]))
proto_case("HUGE", ("a shot over the cap is left out, and not drawn again", ["probe.png", "shot.webp"]))
crashed = proto_case("CRASH", ("a Chrome that writes nothing is not tried again at once", ["probe.png"]))
for e in os.listdir(CACHE):
    p = os.path.join(CACHE, e)
    with open(p, encoding="utf-8") as fh:
        rec = json.load(fh)
    if "failed" in rec:
        w(p, json.dumps({"failed": time.time() - F.RETRY - 1}))
before = len(runs())
figures(crashed, "#")
check(len(runs()) - before, 1, "and is tried again after the retry time")

rel, d = doc("late-2026-01-02")
w(os.path.join(d, "prototype", "index.html"), "<p>late</p>")
before = len(runs())
check((figures(rel, "#", deadline=time.time() + 2), len(runs()) - before), ([], 0), "no Chrome so close to the deadline")
STAND.chrome_path = lambda: None
check((figures(rel, "#"), len(runs()) - before), ([], 0), "no Chrome, no shot")
STAND.chrome_path = lambda: CHROME
check(kinds(figures(rel, "#")), ["shot"], "neither left a mark: it is drawn when it can be")
rel, d = doc("noindex-2026-01-02")
w(os.path.join(d, "prototype", "page.html"), "<p>x</p>")
check(figures(rel, "#"), [], "a prototype folder with no index.html")
os.symlink(os.path.join(proto, "index.html"), os.path.join(d, "prototype", "index.html"))
check(figures(rel, "#"), [], "an index.html that is a link")


def gone(pid):
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


rel, d = doc("hang-2026-01-02")
w(os.path.join(d, "prototype", "index.html"), "<p>HANG</p>")
kept = F.SHOT_TIMEOUT
F.SHOT_TIMEOUT = 15
start = time.time()
check((figures(rel, "#"), time.time() - start < 60), ([], True), "a hung Chrome is ended")
with open(CHILD, encoding="utf-8") as fh:
    check(gone(int(fh.read())), True, "its whole process group with it")
F.SHOT_TIMEOUT = kept
os.unlink(CHILD)
rel, d = doc("cut-2026-01-02")
w(os.path.join(d, "prototype", "index.html"), "<p>HANG late</p>")
entries = set(os.listdir(CACHE))
check((figures(rel, "#", deadline=time.time() + 12), set(os.listdir(CACHE)) - entries), ([], set()),
      "a run the caller's deadline cut short marks nothing against the page")

# --- the diagram -----------------------------------------------------------------------------------------------------
print("the doc's diagram")
rel, d = doc("drawn-2026-01-02")
text = fence("REFUSED") + fence("SECOND") + fence("THIRD")
del DRAWN[:]
got = figures(rel, text)
mime, data = decoded(got[0]["src"])
check((kinds(got), got[0]["caption"], got[0]["w"], got[0]["h"]), (["diagram"], "How it works", 300, 100),
      "the first fence that draws")
check((mime, b"SECOND" in data, b'style="background:#fff"' in data, b"dark" in data),
      ("image/svg+xml", True, True, False), "the light one, on white")
check(CALLS, [3], "one call draws them all: a refused fence sent alone reads as a run that failed")
del DRAWN[:]
figures(rel, text)
check(DRAWN, [], "the second pass draws nothing")
when = time.time() + 100
figures(rel, fence("TIMED"), deadline=when)
check(DRAWN[-1][1], when + 6, "keel keeps its deploy's reserve: the deadline handed on holds it")
del DRAWN[:]
check((figures(rel, fence("LATER") + fence("NEXT")), len(DRAWN)), ([], 2),
      "a fence that only missed this time stands as the first")
check(figures(rel, fence("HEAVY") + fence("NEXT")), [], "the first that draws being over the cap, none is shown")
check(figures(rel, "```python\nx\n```\n"), [], "no mermaid fence, no diagram")

# --- together --------------------------------------------------------------------------------------------------------
print("together")
rel, d = doc("all-2026-01-02")
w(os.path.join(d, "system.svg"), SVG)
w(os.path.join(d, "prototype", "index.html"), "<p>all</p>")
text = fence("ALL") + "![a](all-2026-01-02/system.svg)\n"
del DRAWN[:]
check((kinds(figures(rel, text)), DRAWN), (["image", "shot"], []), "at most two, picture then prototype")
check(kinds(figures(rel, fence("ALL"))), ["shot", "diagram"], "with no picture: prototype then diagram")
STAND.safe_svg = None
check(kinds(figures(rel, text)), ["shot", "diagram"], "one source that raises costs only itself")
STAND.safe_svg = REAL.safe_svg
names = lambda word: lambda t: word in t   # noqa: E731
check([kinds(figures(rel, text, hides=names(w_))) for w_ in ("![a]", "ALL", "<svg", "<")],
      [["shot", "diagram"], ["image", "shot"], ["shot", "diagram"], ["diagram"]],
      "a source with a hidden word is left out: the image line, the diagram, the svg's own text, the prototype's page")
STAND.safe_svg = REAL.safe_svg
F._KEEL[:] = [None]
check(kinds(figures(rel, text)), ["shot"], "no keel: what was drawn before is still shown")
fresh, fd = doc("unkept-2026-01-02")
w(os.path.join(fd, "system.svg"), SVG)
w(os.path.join(fd, "prototype", "index.html"), "<p>unkept</p>")
check(figures(fresh, fence("UNKEPT") + "![a](unkept-2026-01-02/system.svg)\n"), [], "and nothing new draws, nothing raises")
F._KEEL[:] = [STAND]
for bad in ((TOP, "/etc/hosts", "x"), (TOP, "docs/../../x.md", "x"), (TOP, "docs/notes.txt", "x"), (None, rel, "x"),
            (TOP, None, "x"), (os.path.join(T, "no-such"), rel, "![a](all-2026-01-02/system.svg)")):
    with contextlib.redirect_stderr(io.StringIO()):
        check(F.figures(*bad), [], "nothing, and no error, for %r" % (bad[1],))
check(figures(rel, None), figures(rel, ""), "no text is an empty doc")

print("the cache")
old = w(os.path.join(CACHE, "0" * 64 + ".json"), "{}")
half = w(os.path.join(CACHE, "1" * 64 + ".json.abc.tmp"), "{")
other = w(os.path.join(CACHE, "notes.txt"), "kept")
for p in (old, half, other):
    os.utime(p, (time.time() - F.KEEP - 60,) * 2)
used = sorted(e for e in os.listdir(CACHE) if F.ENTRY.match(e) and e[0] not in "01")
rel, d = doc("proto-2026-01-02")
figures(rel, "#")
check((os.path.exists(old), os.path.exists(half), os.path.exists(other)), (False, False, True),
      "entries unused for 30 days go; a file not its own stays")
check(set(used) <= set(os.listdir(CACHE)), True, "younger entries stay")

GTOP = os.path.join(T, "transcripts")   # the fixture config's guarded name
os.makedirs(os.path.join(GTOP, ".git"))
rel, d = doc("guarded-2026-01-02", top=GTOP)
w(os.path.join(d, "prototype", "index.html"), "<p>guarded page</p>")
entries = set(os.listdir(CACHE))
before = len(runs())
check((kinds(figures(rel, fence("OURS"), top=GTOP)), set(os.listdir(CACHE)) - entries), (["shot", "diagram"], set()),
      "a guarded checkout's pictures never reach the shared cache")
check(len(os.listdir(os.path.join(GTOP, ".git", "helm-figures"))), 2, "they are kept in its own .git")
figures(rel, fence("OURS"), top=GTOP)
check(len(runs()) - before, 2, "and found there")
shutil.rmtree(os.path.join(GTOP, ".git"))
w(os.path.join(GTOP, ".git"), "gitdir: elsewhere\n")
check((kinds(figures(rel, "#", top=GTOP)), set(os.listdir(CACHE)) - entries), (["shot"], set()),
      "a guarded worktree draws and keeps nothing")

print("the PNG reader")
random.seed(7)
pixels = [[(random.randrange(256), random.randrange(256), random.randrange(256)) for _ in range(9)] for _ in range(10)]
bpp, rows = F._png_rows(png(9, 10, lambda x, y: pixels[y][x], filters=(0, 1, 2, 3, 4)))
check((bpp, rows == [bytes(v for p in row for v in p) for row in pixels]), (3, True), "every filter undone")
ground = png(240, 135, lambda x, y: (20 + y // 8, 30 + y // 6, 60) if y > 12 else (24, 24, 28))
lines = png(240, 135, lambda x, y: (20, 20, 20) if y % 12 < 6 and x % 5 < 2 and x < 120 else (250, 250, 250))
check((F._nearly_blank(ground), F._nearly_blank(lines)), (True, False), "a gradient and a bar are blank; text is not")

# --- goals -----------------------------------------------------------------------------------------------------------
print("goals' numbers")


def goal(today, target, measured=None):
    return F.chart({"metric": "m", "today": today, "target": target, "measured": measured})


def bar(was, target, landed=None, unit=""):
    return {"was": was, "target": target, "landed": landed, "unit": unit}


for today, target, want in (
        ("19 rounds", "5 rounds", bar(19, 5, unit="rounds")),
        ("19 rounds", "≤ 5", bar(19, 5, unit="rounds")),
        ("9", "≤ 2", bar(9, 2)),
        ("0 of 3 readable", "3 of 3", bar(0, 3, unit="of 3")),
        ("14: in 14 days 16 limit moves and 8 words", "≤ 3", bar(14, 3)),
        ("1 (some step S5)", "0", bar(1, 0)),
        ("0 (used a flag)", "100 % via a row", bar(0, 100, unit="%")),
        ("40%", "under 10%", bar(40, 10, unit="%")),
        ("1, by rule", "3 or more a scope", bar(1, 3)),
        ("$3.50 a run", "under $1", bar(3.5, 1, unit="$")),
        ("$1.2k", "$900", bar(1200, 900, unit="$")),
        ("$3M a year", "$500k a year", bar(3000000, 500000, unit="$")),
        ("10k rows", "8000", bar(10000, 8000, unit="rows")),
        ("3 a day", "1 daily", bar(3, 1)),
        ("3 a day", "0 a week", bar(3, 0)),
        ("1,200 lines", "300 lines", bar(1200, 300, unit="lines")),
        ("6h", "under 1 hour", bar(6, 1, unit="h")),
        ("3 days on 2026-01-02", "1 day", bar(3, 1, unit="days")),
        ("**12** [open](docs/x.md) cards", "0", bar(12, 0, unit="open"))):
    check(goal(today, target), want, "%r to %r" % (today, target))

for today, target, label in (
        ("19 for H, 5 for the old design", "5", "two answers"),
        ("5; unmeasured", "≤ 5; 0", "two targets"),
        ("over 5 in 6 of 22 resets", "≤ 2 on an open login, ≤ 5 on a lent one", "numbers after the number"),
        ("28", "under 28 once it runs", "no change to draw"),
        ("0.87 (13 in 15)", "upper bound under 0.2", "a number that does not head its words"),
        ("4 of 8: the pair", "every slot with 30 looks", "no number at the target's head"),
        ("2 for six scopes", "1", "a second subject"),
        ("none can be made", "0", "words"),
        ("#1848 stopped after 3 rounds", "1", "a reference"),
        ("S4 held: 4, 7, 5", "1", "a step's name"),
        ("3-4", "1", "a range"),
        ("3 to 5", "1", "a range in words"),
        ("2026-01-02", "1", "a date"),
        ("5 days", "3 hours", "units that differ"),
        ("3 a day", "10 a week", "counts over different spans"),
        ("$5 a day", "$100 a month", "money over different spans"),
        ("40 minutes a day", "10 minutes weekly", "time over different spans"),
        ("$5m", "$900", "a size it does not read"),
        ("3 million", "2", "a size in words"),
        ("40%", "3", "a share against a count"),
        ("$4", "2 runs", "money against runs"),
        ("2 of 8", "3 of 3", "parts of different wholes"),
        ("4", "3 of 3", "a count against a part"),
        ("12 open lines and an old…", "0", "words cut short"),
        ("", "0", "nothing"),
        ("3", None, "no target")):
    check(goal(today, target), None, "no bar for %s: %r to %r" % (label, today, target))

check(goal("9 rounds", "2", "3 rounds: the last loop"), bar(9, 2, 3, "rounds"), "a measurement in the same unit lands")
check(goal("9 rounds", "2", "0"), bar(9, 2, 0, "rounds"), "nought lands")
check(goal("9 rounds", "2", "3 days"), bar(9, 2, None, "rounds"), "one in another unit does not")
check(goal("9", "2", "19.4 moves a week over 22 days"), bar(9, 2), "nor one that says two numbers")
check(goal("9", "2", "held its two weeks"), bar(9, 2), "nor words")
check([F.chart(x) for x in (None, {}, {"today": 7, "target": object()}, "goal")], [None] * 4, "nothing raises")

sys.exit(1 if fails else 0)
