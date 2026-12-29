#!/usr/bin/env bash
# What a job downloaded at job time (ci-cache, 2026-12-02; the owner: "let's look into what's actually still
# pulling in dependencies ... Make sure cache doesn't hide that problem"). A self-hosted Linux runner's image
# bakes what a suite installs (ci-provider's RUNNER_CONTAINERFILE), and its checkout starts from the image's
# seed; this script says what a job still fetched, so a pin that moved past the image, a new install in a
# suite, or a stale seed shows in the job's own log instead of hiding behind a cache.
#
# Two readings, one exact and one named:
#   - the bytes the job's network interfaces carried in each phase (/proc/net/dev, every interface but lo):
#     exact, whatever fetched them, a cache in front of them or none. On a runner whose every job is a fresh
#     container the counters start with the container, so the first reading is the runner's own setup (its
#     session and the actions it downloads) and nothing a job fetches is left out.
#   - each call of a package manager (npm, npx, pip, pip3, uv, apt-get, apt, gem), by a wrapper first on the
#     suite's PATH: the command, and the bytes that arrived while it ran (side by side with another download
#     the two share them). Zero bytes is a hit of the image's own cache; a suite's stub of the same name, put
#     ahead on PATH by the suite, is never wrapped.
# A download neither names (a suite's own curl, a python urlopen) is still in the phase's bytes, reported
# as unnamed.
#
#   fetch-meter.sh mark <phase>            the phase that just ended: checkout, tools, suite
#   fetch-meter.sh shims                   write a wrapper of each package manager on PATH into <state>/bin and
#                                          print that folder
#   fetch-meter.sh run <state> <tool> …    a wrapper's call: run the real <tool>, record what arrived
#   fetch-meter.sh report <id>             the job's lines, its summary row, and a warning per flagged download
# <state> is $FETCH_METER_DIR, else $RUNNER_TEMP/fetch-meter. The job's first step, which runs before any
# checkout, copies /proc/net/dev to <state>/start itself (check-linux.yml's "seed the checkout").
# Flags are warnings (GitHub's `::warning::`), never a failed job: a pin bumped on a branch must not turn every
# pull request red until each host is installed again. They are raised only where the image bakes
# (REGATTA_LINUX_CACHE), since a hosted runner downloads its tools by design. What fails is the host's own
# `ci-provider --runner check`, whose cases compare the image with the repo's pins.
set -u
verb="${1:-}"
[ "$verb" = run ] || state="${FETCH_METER_DIR:-${RUNNER_TEMP:-}/fetch-meter}"
net_file="${FETCH_METER_NET:-/proc/net/dev}"
# what a baked runner may still fetch before a flag: a named call's or the tools step's floor (a registry's
# metadata probe, a telemetry ping), the suite's unnamed bytes, and a checkout past a seed about a week old
FLOOR=$((256 * 1024)); UNNAMED=$((2 * 1024 * 1024)); CHECKOUT=$((24 * 1024 * 1024))
WRAPPED="npm npx pip pip3 uv apt-get apt gem"
# the line every wrapper carries, so a wrapper's walk to the real tool passes over any meter's wrapper: its own
# folder spelt another way (a trailing slash, a resolved link), or a nested run's folder of the same tool
MARK="# fetch-meter wrapper"

net() {   # net [<file>]: "<rx> <tx>", the bytes of every interface but lo; "0 0" where the file does not read
  local rx=0 tx=0 line
  while IFS= read -r line; do
    case $line in *:*) ;; *) continue ;; esac
    set -f
    # shellcheck disable=SC2086  # the fields of one /proc/net/dev line, split on purpose (no globbing: set -f)
    set -- ${line/:/ }
    set +f
    [ "$#" -ge 10 ] || continue
    case $1 in lo) continue ;; esac
    case $2${10} in *[!0-9]*) continue ;; esac
    rx=$((rx + $2)); tx=$((tx + ${10}))
  done < "${1:-$net_file}" 2>/dev/null
  echo "$rx $tx"
}

mb() {   # mb <bytes>: "12.3 MB", or "0" for nothing
  if [ "$1" -le 0 ] 2>/dev/null; then echo 0; else awk -v b="$1" 'BEGIN { printf "%.1f MB", b / 1048576 }'; fi
}

case "$verb" in
mark)
  [ -n "${2:-}" ] && [ "$state" != /fetch-meter ] || { echo "fetch-meter: mark <phase>, with RUNNER_TEMP or FETCH_METER_DIR set" >&2; exit 2; }
  mkdir -p "$state" && echo "$2 $(net)" >> "$state/marks"
  ;;
shims)
  [ "$state" != /fetch-meter ] || { echo "fetch-meter: shims needs RUNNER_TEMP or FETCH_METER_DIR" >&2; exit 2; }
  self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
  mkdir -p "$state/bin" || exit 1
  for t in $WRAPPED; do
    # only a tool this PATH holds: a wrapper of one the image lacks would answer a suite's `command -v` for it
    rm -f "$state/bin/$t"
    PATH="${PATH//$state\/bin:/}" command -v "$t" > /dev/null 2>&1 || continue
    # a wrapper names bash, its state and this script by path: a suite that clears the environment, or keeps on PATH
    # only the tool's own folder, still records
    printf '#!/bin/sh\n%s\nexec %q %q run %q %q "$@"\n' "$MARK" "$BASH" "$self" "$state" "$t" > "$state/bin/$t" \
      && chmod 755 "$state/bin/$t" || exit 1
  done
  echo "$state/bin"
  ;;
run)
  state="$2"; tool="$3"; shift 3
  # the real tool: the next one on PATH that is no meter's wrapper, as the caller would have found it
  real=""; rest="$PATH:"
  while [ -n "$rest" ]; do
    d="${rest%%:*}"; rest="${rest#*:}"
    [ -n "$d" ] && [ -f "$d/$tool" ] && [ -x "$d/$tool" ] || continue
    [ ! "$d/$tool" -ef "$state/bin/$tool" ] || continue
    head -c 512 "$d/$tool" 2>/dev/null | grep -qxF "$MARK" && continue
    real="$d/$tool"; break
  done
  [ -n "$real" ] || { echo "$tool: command not found" >&2; exit 127; }
  # the phase it runs in (the marks so far: 0 the checkout, 1 the tools step, 2 the suite), and whether another
  # wrapped call holds it: a nested call's bytes are its caller's too (`npm run check` runs `npm run compile`)
  phase=$({ wc -l < "$state/marks"; } 2>/dev/null | tr -d ' '); depth=$(( ${FETCH_METER_DEPTH:-0} + 1 ))
  export FETCH_METER_DEPTH="$depth"
  before="$(net)"
  # a child the wrapper waits on, its stdin the caller's (a background job's is /dev/null otherwise): a TERM or HUP
  # sent to the wrapper alone reaches the tool, which would outlive a wrapper that just died. A background child
  # starts with INT and QUIT ignored, which a Python tool keeps: perl puts both back before it execs the tool, so
  # a forwarded INT reaches it too (where perl is absent, INT reaches only a tool that sets its own, as Node does).
  # A KILL to the wrapper leaves the tool to run on: it cannot be forwarded
  if command -v perl > /dev/null 2>&1; then
    perl -e '$SIG{INT} = $SIG{QUIT} = "DEFAULT"; exec { $ARGV[0] } @ARGV or exit 127' "$real" "$@" <&0 &
  else
    "$real" "$@" <&0 &
  fi
  child=$!
  trap 'kill -TERM "$child" 2>/dev/null' TERM
  trap 'kill -INT "$child" 2>/dev/null' INT
  trap 'kill -HUP "$child" 2>/dev/null' HUP
  rc=0; wait "$child" || rc=$?
  while kill -0 "$child" 2>/dev/null; do rc=0; wait "$child" || rc=$?; done
  after="$(net)"
  what="$(printf '%s ' "$@" | tr '\t\n' '  ')"
  printf '%s\t%s\t%s\t%s\t%s\n' "$tool" "$(( ${after% *} - ${before% *} ))" "${what:0:160}" "${phase:-0}" "$depth" \
    >> "$state/named" 2>/dev/null || true
  exit "$rc"
  ;;
report)
  id="${2:-?}"
  [ -f "$state/marks" ] || { echo "fetch-meter: $id — no reading (this head's linux-tools.sh marks none)"; exit 0; }
  baked="${REGATTA_LINUX_CACHE:-}"
  prev_rx=""; prev_tx=""; setup=""; up=0; line="id=$id"; said=""; flags=0; warn=""
  if [ -f "$state/start" ]; then
    s="$(net "$state/start")"; prev_rx="${s% *}"; prev_tx="${s#* }"
    # only a fresh container's counters start at zero: there the first reading is the runner's own setup
    if [ -n "$baked" ]; then setup="$prev_rx"; line="$line setup=$setup"; said="setup $(mb "$setup")"; fi
  fi
  checkout=""; tools=""; suite=""
  while read -r phase rx tx; do
    case $rx$tx in ''|*[!0-9]*) continue ;; esac
    if [ -n "$prev_rx" ]; then
      d=$((rx - prev_rx)); up=$((up + tx - prev_tx))
      case $phase in checkout) checkout=$d ;; tools) tools=$d ;; suite) suite=$d ;; esac
      line="$line $phase=$d"; said="${said:+$said, }$phase $(mb "$d")"
    fi
    prev_rx=$rx; prev_tx=$tx
  done < "$state/marks"
  named=0; calls=""
  if [ -f "$state/named" ]; then
    # every call is listed (a nested one indented under its caller); only the suite's outermost calls are taken
    # from its bytes and flagged one by one: a nested call's bytes are its caller's, and a tools-step call is
    # flagged by the tools step's own line below, which says the same bytes
    while IFS=$'\t' read -r tool bytes what phase depth; do
      case $bytes in ''|*[!0-9-]*) continue ;; esac
      case $phase in ''|*[!0-9]*) phase=2 ;; esac
      case $depth in ''|*[!0-9]*) depth=1 ;; esac
      if [ "$bytes" -gt "$FLOOR" ]; then hit="downloaded at job time"; else hit="nothing downloaded: a cache hit, or no fetch"; fi
      pad="  "; [ "$depth" -le 1 ] || pad="    "
      calls="$calls"$'\n'"$pad$tool ${what% }: $(mb "$bytes") ($hit)"
      [ "$phase" -ge 2 ] && [ "$depth" -le 1 ] || continue
      named=$((named + bytes))
      if [ -n "$baked" ] && [ "$bytes" -gt "$FLOOR" ]; then
        flags=$((flags + 1))
        warn="$warn"$'\n'"::warning title=job-time install ($id)::$tool ${what% } downloaded $(mb "$bytes") in this job: the runner image should hold it (ci-provider's RUNNER_CONTAINERFILE bakes it at --runner install), or this branch moved past what it holds"
      fi
    done < "$state/named"
    line="$line named=$named"
  fi
  if [ -n "$baked" ]; then
    if [ -n "$tools" ] && [ "$tools" -gt "$FLOOR" ]; then
      flags=$((flags + 1))
      warn="$warn"$'\n'"::warning title=job-time install ($id)::linux-tools.sh downloaded $(mb "$tools") on a runner whose image bakes its tools: a pin moved past the image (its log above names which); --runner install bakes it"
    fi
    if [ -n "$suite" ] && [ $((suite - named)) -gt "$UNNAMED" ]; then
      flags=$((flags + 1))
      warn="$warn"$'\n'"::warning title=job-time download ($id)::the suite downloaded $(mb $((suite - named))) through no package manager the meter wraps (a curl, a urlopen): find it, then bake it into the runner image or stand it in"
    fi
    if [ -n "$checkout" ] && [ "$checkout" -gt "$CHECKOUT" ]; then
      flags=$((flags + 1))
      warn="$warn"$'\n'"::warning title=stale checkout seed ($id)::the checkout fetched $(mb "$checkout"): the image's seed of main is old or absent; ci-provider --runner seed refreshes it"
    fi
  fi
  echo "fetch-meter: $id — ${said:-no phase read}${said:+ down}; $(mb "$up") up${calls}"
  echo "fetch-meter: $line up=$up flags=$flags"
  [ -z "$warn" ] || printf '%s\n' "${warn#$'\n'}"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    { echo "**fetch-meter** \`$id\`: ${said:-no phase read}${said:+ down}; $(mb "$up") up; $flags flagged"
      [ -z "$calls" ] || printf '%s\n' "${calls#$'\n'}" | sed 's/^  /- /'
      echo; } >> "$GITHUB_STEP_SUMMARY" 2>/dev/null || true
  fi
  ;;
*)
  echo "usage: fetch-meter.sh mark <phase> | shims | run <state> <tool> … | report <id>" >&2; exit 2 ;;
esac
