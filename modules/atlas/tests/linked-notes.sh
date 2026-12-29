#!/usr/bin/env bash
# bin/linked-notes and the kit's two skills that run it, on scratch repositories and a scratch store: same-name clones,
# linked worktrees, changed notes, mixed roots, revocation. No Antigravity, no hook, no network.
#   bash modules/atlas/tests/linked-notes.sh
set -u
export PYTHONDONTWRITEBYTECODE=1
# a note's preview and its save must fall on one day: a zone in which it is now 12:xx (wharf-runs' config_fixture.sh, pin_midday)
TZ="MIDDAY$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
exec python3 "$(cd "$(dirname "$0")" && pwd)/linked_notes_test.py"
