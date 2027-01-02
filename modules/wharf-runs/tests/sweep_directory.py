"""Temporary homes for queue cases whose sweep can leave a detached writer."""
import os
import shutil
import sys
import tempfile
import time


class SweepDirectory:
    """Register cleanup with unittest. No finalizer retries a folder we gave up on."""

    def __init__(self, *, watch=True):
        self.name = tempfile.mkdtemp()
        self.watch = watch

    def cleanup(self):
        deadline = time.monotonic() + 3
        while True:
            try:
                shutil.rmtree(self.name)
            except OSError:
                # A helper can add a file between scandir and rmdir, or move one away.
                pass
            if not self.watch and not os.path.lexists(self.name):
                return
            # Absence between writes is temporary. Leave at least half a second
            # after the last removal to see a still-active writer recreate the tree.
            remaining = deadline - time.monotonic()
            if remaining <= 0.75:
                time.sleep(max(0, remaining))
                break
            time.sleep(0.25)
        if os.path.lexists(self.name):
            print(f"Sweep cleanup left {self.name} behind", file=sys.stderr)
