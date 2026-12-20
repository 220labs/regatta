#!/usr/bin/env python3
"""Run `discord-rig ideas` and cut it dead (exit 9, no cleanup) right after a stage of the Nth idea.

  python3 cut.py <tool> <stage> <n>      stage: note, state, cursor or reaction

The tool calls `_stage(stage, message id)` as each stage of an idea is done; this replaces it, so the suite
can prove a run cut anywhere files nothing twice on the next one.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from importlib.machinery import SourceFileLoader


def main() -> int:
    tool, stage, nth = sys.argv[1], sys.argv[2], int(sys.argv[3])
    loader = SourceFileLoader("discord_rig_cut", tool)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        return 2
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    seen: list[str] = []

    def cut(at: str, mid: str) -> None:
        if at == stage:
            seen.append(mid)
            if len(seen) == nth:
                sys.stdout.flush()
                os._exit(9)

    mod._stage = cut
    return int(mod.main(["ideas"]))


if __name__ == "__main__":
    sys.exit(main())
