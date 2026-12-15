"""Append and read a UTF-8 ship's log, one entry per line."""
from __future__ import annotations

from pathlib import Path


def append(path: str | Path, entry: str) -> None:
    if not entry or "\n" in entry or "\r" in entry:
        raise ValueError("an entry must be one nonempty line")
    with Path(path).open("a", encoding="utf-8") as stream:
        stream.write(entry + "\n")


def read(path: str | Path) -> list[str]:
    p = Path(path)
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []
