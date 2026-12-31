# Changelog — drive-rig

## Unreleased

- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- The module: `find`, `access`, `share`, `unshare`, `download`, `check` and `login` through Drive's API, with no browser.
  Named people only, viewer or commenter; whoever has more stops the share; each change is read back from Drive. The
  login is lighthouse's `drive-limits`'. Tested on a stand-in Drive; not yet run on Google's.
