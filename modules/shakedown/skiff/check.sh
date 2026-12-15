#!/bin/sh
set -eu
python3 -m unittest discover -s tests
python3 -c 'from pathlib import Path; import sys; bad = [str(p) + ":" + str(i) for p in Path(".").rglob("*.py") if ".git" not in p.parts for i, line in enumerate(p.read_text().splitlines(), 1) if len(line) > 100]; print("\n".join(bad)) if bad else None; sys.exit(bool(bad))'
