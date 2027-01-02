# Changelog — drive-rig

## Unreleased

- meeting-recordings S17: checked downloads return cleanup failures silently to library callers; `download` keeps its
  path-bearing cleanup warning in the CLI, including after a refused download.
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`.
- `Drive.files` (the paged list) and `save` (the checked download) are functions its verbs call and meet-rig uses with its caller's
  token; a request can carry a file's resource key. The verbs behave as before (meeting-recordings S17).
- The module: `find`, `access`, `share`, `unshare`, `download`, `check` and `login` through Drive's API, with no browser.
  Named people only, viewer or commenter; whoever has more stops the share; each change is read back from Drive. The
  login is lighthouse's `drive-limits`'. Tested on a stand-in Drive; not yet run on Google's.
