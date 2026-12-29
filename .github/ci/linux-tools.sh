#!/usr/bin/env bash
# What the twin's ubuntu runner has and CircleCI's Ubuntu VM may lack, for every `suite` job: the PR
# check's (check-linux.yml on Actions, .circleci/parts/check-linux.yml on CircleCI) and the twin's
# (check.yml's matrix, free CI's S2); CircleCI's twin `linux` job installs its own, inline, to the
# same end. Public since S2 (2026-11-04), beside share.sh.
# Writes the PATH it builds to ~/.linux-path,
# which the step that runs a suite exports (`export PATH="$(cat ~/.linux-path)"`). Never $BASH_ENV:
# every nested non-interactive bash re-reads it, so a suite's own PATH for a stub was overwritten
# (keel's "the CLI's own folder first on PATH" case; the keel Linux fix, 2026-10-27).
#
# python3 is the system one, first on PATH, with apt's PyYAML: the image's python3 is a pyenv shim,
# and a suite that moves HOME lost PyYAML through it (33 "PyYAML is not installed for this python3"
# lines, helm's 82 failures among them, on main b0d03c98's run, 2026-10-27; the shim's HOME is
# inferred as the cause, not read).
#
# On a persistent runner (GitHub's RUNNER_ENVIRONMENT `self-hosted`: a Linux host of one's own that takes
# the share's suites, linux-runner 2026-11-04) a job keeps out of what is the runner login's own, as
# AGENTS.md's runner traps and ci-provider's guard step say: HOME and TMPDIR are the job's own, under
# RUNNER_TEMP (which the runner empties after each job, and which check-linux.yml's suite step exports
# alike), `git config --global` writes the job's file, and this script runs no sudo or apt-get: a missing package
# fails the job, naming it, for the image's owner to add (ci-provider's RUNNER_CONTAINERFILE: ci-provider runs a Linux
# runner in a rootless container with no sudo in it, a fresh one a job, D1-C). Node and the claude CLI are kept in
# RUNNER_TOOL_CACHE by version, each marked complete only once it is, so a job on a runner that keeps its tool cache
# takes them as they are. The container keeps none, so its image carries them, in this same layout, where
# REGATTA_LINUX_CACHE names (ci-provider's RUNNER_CONTAINERFILE; ci-download, 2026-11-30: ~175 MB a job had fetched);
# a pin that moved past the image is fetched into the job's container, and the log says so.
set -euo pipefail
src="$(cd "$(dirname "$0")/../.." && pwd)"
persistent=
if [ "${RUNNER_ENVIRONMENT:-}" = self-hosted ]; then
  persistent=1
  : "${RUNNER_TEMP:?a self-hosted job has RUNNER_TEMP}"
  jh="$RUNNER_TEMP/home"
  export HOME="$jh" TMPDIR="$RUNNER_TEMP/tmp" GIT_CONFIG_GLOBAL="$jh/.gitconfig"
  mkdir -p "$HOME" "$TMPDIR"
  cache="${REGATTA_LINUX_CACHE:-${RUNNER_TOOL_CACHE:-$RUNNER_TEMP}/regatta-linux}"
  mkdir -p "$cache"
  # what this job downloads at job time, by phase (ci-cache, 2026-12-02): the checkout ended here, this script
  # below, the suite after it; fetch-meter.sh's header says why. A reading that fails never fails the job
  meter="$src/.github/ci/fetch-meter.sh"
  bash "$meter" mark checkout || true
fi
. /etc/os-release && echo "$PRETTY_NAME; /bin/sh is $(readlink -f /bin/sh); $(ls --version | head -1)"
need=""
# lsof: pickup's `ide_windows` finds a VS Code window by its listening port (a runner image without it failed 19
# test_pickup cases a job in, PR 500's run, runner-lsof). On a self-hosted runner a missing tool fails the job at setup,
# naming the package; elsewhere apt installs it below
for c in jq ruby sqlite3 lsof; do command -v "$c" >/dev/null || need="$need $c"; done
# ps and pgrep are procps's (the process suites, helm's `pgrep -P`, sextant's `pgrep -f`)
{ command -v ps >/dev/null && command -v pgrep >/dev/null; } || need="$need procps"
/usr/bin/python3 -c 'import yaml' 2>/dev/null || need="$need python3-yaml"
# rsync: wharf's tend pulls the transcript mirror with it (test_tend's end-to-end pull). Installed where apt may run;
# a self-hosted runner without it is not failed here (that suite notes the case), its image gains it at the next
# --runner install (transcript-mirror)
command -v rsync >/dev/null || [ -n "$persistent" ] || need="$need rsync"
if [ -n "$need" ]; then
  if [ -n "$persistent" ]; then
    echo "linux-tools: this runner lacks$need: add it to the image (ci-provider's RUNNER_CONTAINERFILE) and run --runner install again; this script runs no sudo on a self-hosted runner" >&2
    exit 1
  fi
  sudo apt-get update -qq && sudo apt-get install -y -qq $need
fi
# the sheep kick road's socket client, websockets 14.0+ (wharf-runs' test_kick_socket runs its stub-server cases only
# where it imports, and this job is where a pull request runs that suite): apt's is too old on 24.04 (10.4), so the
# pure-python wheel from PyPI, checked against its sum, unpacked into the system python3's site-packages (no pip
# there; HOME-independent, as the suites move HOME). The landing review of kick-socket, round 2.
if ! /usr/bin/python3 -c 'import sys; from websockets.version import version as v; sys.exit(int(v.split(".")[0]) < 14)' 2>/dev/null; then
  if [ -n "$persistent" ]; then
    echo "linux-tools: this runner lacks websockets 14+: ci-provider's RUNNER_CONTAINERFILE carries it, so run --runner install again; this script runs no sudo on a self-hosted runner" >&2
    exit 1
  fi
  ws_whl=websockets-15.0.1-py3-none-any.whl
  ws_dir="$(mktemp -d)"
  curl -fsSL --retry 3 "https://files.pythonhosted.org/packages/fa/a8/5b41e0da817d64113292ab1f8247140aac61cbf6cfd085d6a0fa77f4984f/$ws_whl" -o "$ws_dir/$ws_whl"
  (cd "$ws_dir" && echo "f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f  $ws_whl" | sha256sum -c -)
  ws_site="$(/usr/bin/python3 -c 'import site; print(site.getsitepackages()[0])')"
  sudo mkdir -p "$ws_site"
  sudo /usr/bin/python3 -m zipfile -e "$ws_dir/$ws_whl" "$ws_site"
  /usr/bin/python3 -c 'from websockets.sync.client import connect'   # a failed unpack fails the job, never a quiet skip
fi
# the code-quality gate's two binaries (wharf's quality: ruff over the tree, shellcheck's ratchet on the change;
# code-quality S3), at the versions modules/wharf/settings/tools.json pins, each archive checked against its sum
# there: a sum that differs fails the job, as websockets' does. On a persistent runner kept by version in the tool
# cache, as Node is (no sudo either way); a copy without wharf has nothing to fetch. On the PATH written below,
# so `quality` finds them there, and a missing one fails it on Linux.
qdirs=""
if [ -f "$src/modules/wharf/bin/quality" ]; then
  qdest="$(mktemp -d)"   # the job's own; it lives as long as the job
  # made first: find on a missing folder exits 1, which pipefail and set -e turn into a silent failed job
  [ -z "$persistent" ] || { qdest="$cache/quality-tools"; mkdir -p "$qdest"; }
  qhad="$(find "$qdest" -mindepth 2 -maxdepth 2 -name .complete | wc -l | tr -d ' ')"
  qdirs="$(/usr/bin/python3 "$src/modules/wharf/bin/quality" --fetch-tools "$qdest" ruff shellcheck | paste -sd: -)"
  [ -n "$qdirs" ] || { echo "linux-tools: the quality gate's tools were not fetched" >&2; exit 1; }
  qnow="$(find "$qdest" -mindepth 2 -maxdepth 2 -name .complete | wc -l | tr -d ' ')"
  if [ -n "$persistent" ]; then
    if [ "$qnow" = "$qhad" ]; then echo "quality's tools: kept (the runner image's, or an earlier job's)"
    elif [ -n "${REGATTA_LINUX_CACHE:-}" ]; then echo "quality's tools: $((qnow - qhad)) fetched here: tools.json's pin is past the runner image's; --runner install bakes it"
    else echo "quality's tools: $((qnow - qhad)) fetched into the tool cache: this runner's image bakes none; --runner install bakes them"; fi
  fi
fi
# Node as the twin's check.yml asks for it (node-version: 22, the newest 22.x; lighthouse needs
# 22.13+), checked against nodejs.org's own sums. The build is the userland's, so dpkg's architecture names it
# (amd64 is Node's x64, arm64 its arm64: an Oracle A1 runner's, free CI S6), as linux-local's Containerfile does;
# `uname -m` (the kernel's aarch64, x86_64) only where there is no dpkg
arch="$(dpkg --print-architecture 2>/dev/null || uname -m)"
case "$arch" in
  amd64|x86_64) arch=x64 ;;
  arm64|aarch64) arch=arm64 ;;
  *) echo "linux-tools: no Node build for $arch" >&2; exit 1 ;;
esac
# On a runner whose image bakes the tools (REGATTA_LINUX_CACHE) the image's Node 22 serves as it is, with no lookup at
# nodejs.org: a job downloads nothing (ci-download, 2026-11-30), and the image's weekly rebuild takes nodejs.org's
# newest. Anywhere else the newest 22.x is looked up, kept where an earlier job left it, else fetched and checked
node="$HOME/node"
baked=
if [ -n "$persistent" ] && [ -n "${REGATTA_LINUX_CACHE:-}" ]; then
  baked="$(find "$cache" -mindepth 1 -maxdepth 1 -name "node-v22.*-linux-$arch" | sort -V | tail -1)"
fi
if [ -n "$baked" ] && [ -e "$baked/.complete" ]; then
  echo "Node: ${baked##*/}, kept (the runner image's)"
  node="$baked"
else
  base=https://nodejs.org/dist/latest-v22.x
  work="$(mktemp -d)"
  curl -fsSL "$base/SHASUMS256.txt" -o "$work/sums"
  tarball="$(awk -v a="linux-$arch" '$2 ~ (a "\\.tar\\.xz$") {print $2}' "$work/sums")"
  [ -n "$tarball" ] || { echo "linux-tools: nodejs.org lists no linux-$arch build" >&2; exit 1; }
  [ -z "$persistent" ] || node="$cache/${tarball%.tar.xz}"
  if [ -e "$node/.complete" ]; then
    echo "Node: ${tarball%.tar.xz}, kept (an earlier job's)"
  else
    [ -z "$persistent" ] || echo "Node: ${tarball%.tar.xz} fetched into the tool cache: this runner's image bakes none; --runner install bakes it"
    (cd "$work" && curl -fsSLO "$base/$tarball" && grep " $tarball\$" sums | sha256sum -c -)
    rm -rf "$node" && mkdir -p "$node" && tar -xJf "$work/$tarball" -C "$node" --strip-components=1
    touch "$node/.complete"
  fi
fi
path="${qdirs:+$qdirs:}$node/bin:/usr/bin:$PATH"
# the claude CLI at the version the twin's check.yml pins, read from it; on a persistent runner in a
# prefix of its own, so the kept Node stays as nodejs.org made it
# (ci-provider's CLI_PIN is the same pattern: the image bakes the folder this names)
cli="$(grep -Eo '@anthropic-ai/claude-code@[0-9]+(\.[0-9]+)*' "$src/.github/workflows/check.yml" | head -1)"
if [ -n "$persistent" ]; then
  prefix="$cache/claude-code-${cli##*@}"
  path="$prefix/bin:$path"
fi
# the meter's wrappers of the package managers, first on the suite's PATH and on this script's from here on (its own
# npm below): each call's bytes are named in the job's report, a hit of the image's cache as zero
if [ -n "$persistent" ] && shims="$(PATH="$path" bash "$meter" shims)" && [ -n "$shims" ]; then path="$shims:$path"; fi
printf '%s\n' "$path" > "$HOME/.linux-path"
export PATH="$path"
if [ -z "$persistent" ]; then
  npm install -g "$cli"
elif [ -e "$prefix/.complete" ]; then
  echo "claude: ${cli##*@}, kept (the runner image's, or an earlier job's)"
else
  if [ -n "${REGATTA_LINUX_CACHE:-}" ]; then echo "claude: ${cli##*@} fetched here: check.yml's pin is past the runner image's; --runner install bakes it"
  else echo "claude: ${cli##*@} fetched into the tool cache: this runner's image bakes none; --runner install bakes it"; fi
  rm -rf "$prefix" && npm install -g --prefix "$prefix" "$cli"
  touch "$prefix/.complete"
fi
git config --global user.name "CI"
git config --global user.email ci@example.invalid
git config --global init.defaultBranch main
echo "python3 is $(command -v python3): $(python3 -c 'import yaml; print("PyYAML", yaml.__version__)'); $(python3 -c 'import websockets; print("websockets", websockets.__version__)' 2>/dev/null || echo 'no websockets')"
node --version && claude --version
[ -z "$qdirs" ] || echo "quality's tools: $(ruff --version); shellcheck $(shellcheck --version | sed -n 's/^version: //p')"
[ -z "$persistent" ] || bash "$meter" mark tools || true
