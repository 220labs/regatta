#!/usr/bin/env bash
# bin/agy-kit, libexec/agy-release and libexec/agy-rehearse on a scratch HOME: a release built from a scratch repository and
# signed with a key made here, stand-ins for macOS, Apple's compiler, curl, Node and the Spacesheep package. No Antigravity, no sign-in, no network, no Messages.
#   bash modules/regatta/tests/agy-kit.sh
# With AGY_KIT_SPACESHEEP_TGZ=<the pinned npm tarball> and a real Node, the real package runs too, against a server on loopback.
set -u
export PYTHONDONTWRITEBYTECODE=1
T=$(cd "$(dirname "$0")" && pwd) rc=0
python3 "$T/agy_kit_test.py" || rc=1
python3 "$T/agy_reader_test.py" || rc=1
python3 "$T/agy_rehearse_test.py" || rc=1
exit "$rc"
