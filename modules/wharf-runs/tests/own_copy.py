"""own_copy.py <fixture dir> <copy>: a suite's fixture copied, every text file and link in it that names the folder naming the copy.

lanes.sh's lanes run on one each, so cases that share a queue, a config dir and a HOME can run at once (wharf-runs-test-time).
"""
import os
import re
import shutil
import sys
from pathlib import Path

was, new = sys.argv[1], sys.argv[2]


def copy(a, b):
    try:
        shutil.copy2(a, b, follow_symlinks=False)
    except FileNotFoundError:   # a detached helper's scratch file, gone since the listing
        pass


def left(at, names):   # the other lanes, and bytecode, which holds the folder's name with its length: Python writes it again
    return [n for n in names if n == "__pycache__" or (at == was and re.fullmatch(r"lane\d+(\..*)?", n))]


try:
    shutil.copytree(was, new, symlinks=True, copy_function=copy, ignore=left)
except shutil.Error as e:
    if any(os.path.lexists(one[0]) for one in e.args[0]):   # a folder gone since the listing is as a file gone
        raise
for at, dirs, files in os.walk(new):
    for name in dirs + files:
        p = Path(at) / name
        if p.is_symlink():
            to = os.readlink(p)
            if was in to:
                p.unlink()
                p.symlink_to(to.replace(was, new))
        elif p.is_file():
            text = p.read_bytes()
            if was.encode() in text and b"\0" not in text:
                when = p.stat()
                p.chmod(when.st_mode | 0o200)   # one the fixture made read-only
                p.write_bytes(text.replace(was.encode(), new.encode()))
                p.chmod(when.st_mode)
                os.utime(p, ns=(when.st_atime_ns, when.st_mtime_ns))
