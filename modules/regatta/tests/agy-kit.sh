#!/usr/bin/env bash
# bin/agy-kit and libexec/agy-release on a scratch HOME: a release built from a scratch repository and signed with a key made
# here, stand-ins for macOS, curl, Node and the Spacesheep package. No Antigravity, no sign-in, no network.
#   bash modules/regatta/tests/agy-kit.sh
# With AGY_KIT_SPACESHEEP_TGZ=<the pinned npm tarball> and a real Node, the real package runs too, against a server on loopback.
set -u
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(cd "$(dirname "$0")" && pwd)/agy_kit_test.py"
