#!/usr/bin/env bash
# Synthetic login homes only; this suite makes its own HOME and config in Python.
set -eu
python3 -B "$(dirname "$0")/login_road.py"
