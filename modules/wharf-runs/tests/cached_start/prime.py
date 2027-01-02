"""prime.py <modules/>: write the bytecode of each Python tool and library under <modules>/*/{bin,gate,hooks,lib,libexec}
that has none or an older one. A suite whose cases start tools with bytecode writing off (`-B`, PYTHONDONTWRITEBYTECODE)
reads a cache but never fills it, so a fresh checkout compiled every tool and import at every start. Run by
cached_start.sh. A file that does not read or compile is left for the case that starts it to say, and so is one in LEFT."""
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import cache_from_source
from pathlib import Path

# sitecustomize.py names it too. lighthouse's drive_limits.sh asserts that no cache of it stands in the checkout, which a check line shares between suites
LEFT = {"lighthouse/bin/drive-limits"}


def python(f: Path) -> bool:
    if f.suffix:
        return f.suffix == ".py"
    with open(f, "rb") as said:
        line = said.readline(80)
    return line.startswith(b"#!") and b"python" in line


sys.dont_write_bytecode = False
for part in ("bin", "gate", "hooks", "lib", "libexec"):
    for f in sorted(Path(sys.argv[1]).glob(f"*/{part}/*")):
        try:
            if "/".join(f.parts[-3:]) not in LEFT and f.is_file() and python(f):
                tool = SourceFileLoader("__main__", str(f))
                try:
                    tool.get_code("__main__")
                except EOFError:   # a cache file a full disk cut short: written again
                    Path(cache_from_source(str(f))).unlink()
                    tool.get_code("__main__")
        except (OSError, SyntaxError, ValueError, RecursionError):
            continue
