#!/usr/bin/env python3
"""fence — where a council arm runs: one macOS seatbelt over the arm's box, one proxy as its only door out,
a scratch home holding its own login alone, and only until the CLI has signed in, an environment built from
nothing, and the record read from each CLI's own log. docs/principal-council-isolation-2026-10-29.md, F3–F5,
F7 and S1, as amended by "The council's decision", S0's probes and the owner's word of 2026-10-30 (its
probes/record.md, sections P and Q). Stdlib, Python 3.9.

The box: <arm dir>/box, the one folder an arm may write — `copy/` (the commit's tree), `home/` (its scratch
home), `tmp/`. What the caller keeps (the prompt, the paper, the CLI's log, the proxy's log, the profile)
sits beside the box, out of the arm's reach: a log the record is read from is never one the arm could edit.

    profile(box, port, reads, ro, own) the seatbelt's text: h-lib's narrowed template (H6) with P2's network, OWN the
                                       ports the arm's own servers answer it on (claim_ports)
    claim_ports()                      a few localhost ports held for one arm; ports_env(ports) tells it which
    end_servers(ports, user)           the servers an ended arm left on its ports, ended
    probe(profile_path, box, port, user=, own=)   [] when the profile holds, else each case that did not (no model call)
    wrap(argv, profile_path)           argv under sandbox-exec; wrap_as(argv, profile, user, env) as the arm's own user
    Proxy(hosts, research, log, on_vendor, trigger)   the door: CONNECT and plain http, every address judged at
                                       connect time; ON_VENDOR runs once, at the first allowed connection to a
                                       vendor host but one asked before the login is read (TRIGGER: SIGNIN_HOSTS, else every one)
    arm_home(cli, box, ...)            the scratch home: (env additions, paths kept read-only, its Credential)
    Credential / FirstTool / f7()      F7: the login withdrawn at that first connection, read at the first
                                       tool call, its strings looked for in every file the arm leaves
    arm_env(cli, box, port, home_env)  the environment, from an allowlist (env -i), never the caller's
    drop_box(box, user=)               the per-run keychain deleted, the box removed (as the arm's user, if it has one)
    arm_user / share_box / stage_install   each arm as a macOS user of its own (ARM_USER_KEYS, else its CLI's
                                       builder user; regatta/council-agy-user since 2026-11-04, every arm since
                                       2026-11-14); pipe_argv: Claude's login on a pipe past sudo
    codex_features / claude_mcp        the gates, from each CLI's own listing, never a model's word
    features_diff(listing)             `codex features list` against the pinned CODEX_FEATURES (S5's re-probe)
    codex_off / codex_flags / codex_closed  a use's column of the one Codex table (build, arm, vendor, pass; one-sandbox S7)
    outcomes(cli, log) / offered(cli, log)   the shell commands a log shows run, with their output; the tools
                                       its init event offers (S5's `council fences` judges both)
    record(cli, log, tools)            F5: tool counts, the commands, and why the arm fails
    leave_paths(root) / leave_text(text)          what may not leave: a vault folder, an env file, a credential

Council arms stay on macOS: available() is False elsewhere because the profile and F7's process-environment
probe use Seatbelt and KERN_PROCARGS2. Linux vendor builders share only the agy sign-in/scratch-home helpers;
their native sandbox is checked by wharf-runs. Nothing here calls a model.
"""
import errno
import glob
import hashlib
import ipaddress
import json
import os
import random
import re
import select
import shlex
import shutil
import signal
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import time


class _LoginRoad:
    """login_road, loaded at its first use. fence.py also runs where login_road.py is not beside it:
    renderrelay's ArmBroker stages renderrelay.py and fence.py alone and serves under `python -I`, and
    user_holders() runs this file's source on stdin as the arm's user. Neither road needs a login fact,
    so a top-level import would refuse both for nothing."""

    def __getattr__(self, name):
        import sys as real   # never fence's module-level sys, which suites replace with a stand-in
        # no sys.modules shortcut: a thread that finds login_road there while another still runs its import gets
        # the half-built module (council's parallel arms, 2026-12-15); `import` waits on the module's own lock
        here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
        if here and here not in real.path:
            real.path.insert(0, here)  # cq: path-load the core's hooks folder, beside this file
        import login_road as mod
        return getattr(mod, name)


login_road = _LoginRoad()

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
SECURITY = "/usr/bin/security"
# one `security` call's bound: a prompt it cannot show must not hang an unattended run. A suite's stand-in for
# SECURITY raises it, as its start is the whole call (a loaded CI runner stalled one stand-in start past 20 s,
# job 151931538829)
SECURITY_S = 20

# the OS's folders an arm reads (h-lib.sh's template, H6), /Library narrowed by S4's trial: with none of it, the three
# CLIs, curl through the proxy and their live turns ran, while /usr/bin/git and python3 (xcrun's shims) died loading
# libxcrun from the developer dir; so of /Library only that dir, CommandLineTools here, and developer_dir() adds
# the one `xcode-select -p` names when it is elsewhere (an Xcode.app; the shims still die there, so tools_env() points
# them back here). The unified log keeps no seatbelt report for a sandbox-exec'd process, so the list is by trial, not
# by trace (the doc's "S4 as built").
# Of the OS's db folder only the timezone /etc/localtime names (the seventh landing review: the folder whole held the
# contacts' interaction history, login items, spindump's binary paths and power logs, most of it world-readable), and
# of /dev nothing here: DEV_RULES opens the device nodes a CLI needs and the arm's own ptys, never the owner's
# terminals (the same review: an arm read and wrote another terminal's /dev/ttys node).
VAR_DB = "/private/var/db"
CLT = "/Library/Developer/CommandLineTools"
OS_READS = ("/usr", "/bin", "/sbin", "/System", CLT, "/private/etc",
            os.path.join(VAR_DB, "timezone"), "/private/var/select", "/private/var/run", "/opt/homebrew")
# Apple's shape (its application.sb and com.apple.neagent.sb): a pty only with the sandbox's own pty extension, which
# a pty opened inside the seatbelt carries; /dev itself readable (ttyname() needs the folder); xcrun's link where
# `xcode-select -s` made one
DEV_RULES = """(allow pseudo-tty)
(allow file-read* (literal "/dev") (literal "/dev/autofs_nowait") (literal "%s"))
(allow file-read* file-write* file-ioctl (literal "/dev/null") (literal "/dev/zero") (literal "/dev/random")
  (literal "/dev/urandom") (literal "/dev/dtracehelper") (literal "/dev/tty") (literal "/dev/ptmx") (subpath "/dev/fd"))
(allow file-read* file-write* file-ioctl (require-all (regex #"^/dev/ttys[0-9]+$") (extension "com.apple.sandbox.pty")))""" % (
    os.path.join(VAR_DB, "xcode_select_link"))
_DEVDIR = []

# The hosts each CLI needed through the proxy with research off, as exact names (record P2): a suffix such as
# googleapis.com would admit anyone's bucket. Claude's list has no OAuth refresh host, so a copied token is never
# rotated from an arm; with CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC its telemetry host is not asked for.
VENDOR_HOSTS = {
    "claude": ("api.anthropic.com",),
    "codex": ("chatgpt.com", "ab.chatgpt.com"),
    "agy": ("daily-cloudcode-pa.googleapis.com", "oauth2.googleapis.com", "www.googleapis.com", "play.googleapis.com",
            "antigravity-unleash.goog", "lh3.googleusercontent.com"),
}
PORTS = (443,)            # always; 80 too with research on (plain http)
# The vendor hosts whose first request withdraws the login (F7), where that is not every one of VENDOR_HOSTS: every
# host but the ones a CLI asks before it reads its login. agy 1.4.10 asks its feature-flag host (antigravity-unleash.goog)
# before it reads its keychain, so a withdrawal there took the login before agy had it, on every road (probe U3's
# control, 2026-11-04: "authentication required"); 1.4.12 asked oauth2 first (S4). Only that one host is taken out, so
# the guarantee stays prevention, not detection, for every other vendor host (the landing review's S2): in U3's recorded
# order (u/u-p3-nof7.txt) the first request after the flag host's is oauth2, where U5 withdrew and agy still signed in.
NO_TRIGGER = {
    "agy": ("antigravity-unleash.goog",),
}
SIGNIN_HOSTS = {cli: tuple(h for h in VENDOR_HOSTS[cli] if h not in skip) for cli, skip in NO_TRIGGER.items()}

# Codex's vocabulary, one table with a column per use (one-sandbox S7, R11: the build's list and the arm's were two):
#   build  — a builder's exec turn, a harness run or resume, an unattended Orca worker (wharf-runs' harness_adapters/codex.py)
#   arm    — a council arm on our seatbelt (codex.research_argv's seatbelt road)
#   vendor — a council arm on Codex's own wall (research_argv's vendor road; its start probe holds it off since S6)
#   pass   — an owner-side unattended job on the owner's own login and checkout (`harness run --mode pass`: Evolve's
#            scope pass, 2026-12-18): no approval prompt and no vendor sandbox, the session guards its only wall
# CODEX_USE says each use's wall, the flags that pick it and where its closed folders come from; CODEX_FEATURES says,
# per feature and per use, OFF (passed `--disable`) or KEPT. Every use reads its column here (codex_flags(use),
# codex_closed(use)); no caller keeps a feature list of its own. What a caller turns on stays with it: vendorlib's
# `--enable hooks` for a build, vendorbox's network proxy for the vendor wall, the adapters' `mcp_servers={}`.
OFF, KEPT = "off", "kept"
CODEX_USES = ("build", "arm", "vendor", "pass")
CODEX_USE = {
    "build": {"wall": "vendor", "flags": ("--approve-for-me",),
              "closed": "the builders' generated rows (codex.fence_profile), nothing more"},
    "arm": {"wall": "seatbelt", "flags": ("--dangerously-bypass-approvals-and-sandbox",),
            "closed": "the seatbelt's: fence.profile over the box, every case probe() names"},
    "vendor": {"wall": "vendor", "flags": ('-c', 'approval_policy="never"'),
               "closed": "the builders' rows plus CODEX_ARM_CLOSED (codex_arm_rows, codex_closed)"},
    # The owner, 2026-12-18, on Evolve's scope pass: "we should be using any supported vendor, and make sure we don't
    # create any new sandboxes for that - reuse an existing road. don't handicap the vendors, they should be free to
    # do whatever they need to do their job well." So no wall of the vendor's and none of ours: Codex's approvals and
    # sandbox off, its hooks on and trusted (vendorlib's pair for a build), so the guards a Claude session meets
    # (lighthouse's vendor-hooks: checkpoint and the secrets guard) answer every tool call. The harness refuses the
    # start unless the login's hooks.json holds that entry (codex.pass_guards_why).
    "pass": {"wall": "guards", "flags": ("--dangerously-bypass-approvals-and-sandbox", "--dangerously-bypass-hook-trust",
                                         "--enable", "hooks"),
             "closed": "none: the session guards (checkpoint, the secrets guard) as its hooks, as a Claude session has"},
}

# Codex 0.162.1's features that are on, each judged (codex features list, record S0; probes/codex-features-0.162.1.txt).
# The build column is the exec runs' old APPS_OFF (the account apps, plugins and their installs, the browser and
# computer use: no person is there to authorize one); the vendor column the arm's, the build's and the surfaces
# s6-build.md closes outside the seatbelt.
# The arm column: "off": the arm passes --disable (the Equal terms row, plus the four S1 names) — hygiene, not a fence: a shell can
# start codex again without them, and the account's connectors travel over chatgpt.com, the inference host (P4), so
# what holds is F7, the login gone from disk once codex signed in; "kept": judged harmless to the arm, the shell and
# code mode among them. A feature that is on and not here refuses the arm until it is judged (S1: "a new `stable
# true` name refusing the arm"). codex-cli 0.166.0 turned nine more on (S4's live turn was refused on them,
# probes/codex-features-0.166.0.txt), judged by name, as its binary describes none: off, what reaches plugins, MCP
# OAuth, a setup wizard, API-key programs or an unnamed CLI mode; kept, the model and tool plumbing a turn runs on.
# codex-cli 0.171.0 turned ten more on (a laptop's `council fences`, 2026-11-19, read nine of them; 0.171.0 adds
# tui_workspace; probes/codex-features-0.171.0.txt), judged one by one from the `///` line each carries in
# codex-rs/features/src/lib.rs at the tag rust-v0.171.0, quoted in the row's comment: every one is plumbing of a
# feature already kept (code mode, incremental tools, guardian, image budgets), context the model sees, or a surface
# the arm never runs (the TUI; Bedrock's and GCP's Responses, hosts the proxy never admits): none reaches a host, a
# login or a folder the arm lacks. A gone name (plugin_discovery_prefetch, realtime_conversation, worktrees: `removed`
# in 0.171.0) stays, as 0.166.0 still has them, and 0.171.0 still takes `--disable` of a removed name (an unknown one
# exits 1, "Unknown feature flag"; probed).
CODEX_FEATURES = {
    # name:                                (build, arm, vendor); pass, a copy of build, is added below the table
    "apps":                                (OFF, OFF, OFF),
    "plugins":                             (OFF, OFF, OFF),
    "remote_plugin":                       (OFF, OFF, OFF),
    "plugin_sharing":                      (OFF, OFF, OFF),
    "skill_mcp_dependency_install":        (OFF, OFF, OFF),
    "workspace_dependencies":              (OFF, OFF, OFF),
    "browser_use":                         (OFF, OFF, OFF),
    "browser_use_external":                (OFF, OFF, OFF),
    "browser_use_full_cdp_access":         (OFF, OFF, OFF),
    "computer_use":                        (OFF, OFF, OFF),
    "image_generation":                    (KEPT, OFF, OFF),
    "multi_agent":                         (KEPT, OFF, OFF),
    "daemon_auto_start":                   (KEPT, OFF, OFF),
    "hooks":                               (KEPT, OFF, OFF),   # a build turns hooks on (vendorlib's --enable hooks: the guards run as Codex's hooks)
    "shell_tool":                          (KEPT, KEPT, KEPT),
    "unified_exec":                        (KEPT, KEPT, KEPT),
    "code_mode_host":                      (KEPT, KEPT, KEPT),
    "api_key_model_discovery":             (KEPT, KEPT, OFF),
    "auth_elicitation":                    (KEPT, KEPT, OFF),
    "browser_annotation_api":              (KEPT, KEPT, KEPT),
    "compaction_image_budget":             (KEPT, KEPT, KEPT),
    "content_item_kinds":                  (KEPT, KEPT, KEPT),
    "enable_request_compression":          (KEPT, KEPT, KEPT),
    "fast_mode":                           (KEPT, KEPT, KEPT),
    "goals":                               (KEPT, KEPT, KEPT),
    "guardian_approval":                   (KEPT, KEPT, KEPT),
    "guardian_reuse_parent_compaction":    (KEPT, KEPT, KEPT),
    # judged once for all three (the inventory's difference 12): off for a build, no one there to drive it; kept for an
    # arm on the seatbelt, whose wall holds whatever it reads; off on the vendor wall, which covers commands alone
    "in_app_browser":                      (OFF, KEPT, OFF),
    "in_app_chat":                         (KEPT, KEPT, OFF),
    "in_app_dictation":                    (KEPT, KEPT, OFF),
    "in_app_local_automation":             (KEPT, KEPT, OFF),
    "in_app_updates":                      (KEPT, KEPT, OFF),
    "in_app_voice":                        (KEPT, KEPT, OFF),
    "mentions_v2":                         (KEPT, KEPT, KEPT),
    "realtime_conversation":               (KEPT, KEPT, KEPT),
    "shell_snapshot":                      (KEPT, KEPT, OFF),
    "skill_search":                        (KEPT, KEPT, KEPT),
    "sleep_tool":                          (KEPT, KEPT, KEPT),
    "system_proxy_fallback":               (KEPT, KEPT, OFF),
    "tool_call_mcp_elicitation":           (KEPT, KEPT, OFF),
    "tool_suggest":                        (KEPT, KEPT, KEPT),
    "ultrafast_mode":                      (KEPT, KEPT, KEPT),
    "unbounded_connection_retries":        (KEPT, KEPT, KEPT),
    "unified_exec_tty":                    (KEPT, KEPT, KEPT),
    "view_image":                          (KEPT, KEPT, KEPT),
    "worktrees":                           (KEPT, KEPT, OFF),
    "write_stdin_approval":                (KEPT, KEPT, KEPT),
    "instant_interrupt":                   (KEPT, KEPT, KEPT),
    "api_key_cyber_access_programs":       (KEPT, OFF, OFF),
    "bedrock_setup_wizard":                (KEPT, OFF, OFF),
    "cli_daybreak":                        (KEPT, OFF, OFF),
    "mcp_oauth_refresh_coordination":      (KEPT, OFF, OFF),
    "plugin_discovery_prefetch":           (KEPT, OFF, OFF),
    "code_mode_interrupt":                 (KEPT, KEPT, KEPT),
    "incremental_tools":                   (KEPT, KEPT, KEPT),
    "prediction_preserve_parent_tools":    (KEPT, KEPT, KEPT),
    "reasoning_effort_override":           (KEPT, KEPT, KEPT),
    # 0.171.0
    "code_mode_host_grpc":                 (KEPT, KEPT, KEPT),   # "Use gRPC over stdio for the process-owned code-mode host": code_mode_host's own pipe, no network
    "code_mode_host_output_truncation":    (KEPT, KEPT, KEPT),   # "Truncate output in the process-owned code-mode host before sending it to Core": less, never more
    "deferred_tool_world_state":           (KEPT, KEPT, KEPT),   # "Describe deferred tool namespaces in the model-visible world state": text about tools the arm's flags already gate
    "guardian_include_additional_context": (KEPT, KEPT, KEPT),   # "Include standalone additional-context tool outputs in Guardian review history": guardian_approval's input, kept
    "incremental_tools_legacy":            (KEPT, KEPT, KEPT),   # "Publish incremental tool declarations on regular Amazon Bedrock Responses": a provider the proxy never admits
    "incremental_tools_legacy_gcp":        (KEPT, KEPT, KEPT),   # "Publish incremental tool declarations on regular GCP Responses": a provider the proxy never admits
    "retain_client_tool_outputs":          (KEPT, KEPT, KEPT),   # "Honor client-requested tool-output retention across context windows": context the turn already holds
    "tui_workspace":                       (KEPT, KEPT, KEPT),   # "Enable workspace behavior for side conversations in the owned TUI": the arm runs `codex exec`, no TUI
    "unified_image_budget":                (KEPT, KEPT, KEPT),   # "Apply one shared pixel and token budget to every image, regardless of legacy detail hints": a budget, as compaction_image_budget
    "untrusted_as_tool_output":            (KEPT, KEPT, KEPT),   # "Render client-supplied untrusted context as standalone named tool outputs": untrusted text marked apart, a hardening
    # default off in every release judged: an arm turns it off anyway, so a later default cannot turn it on (record B)
    "memories":                            (KEPT, OFF, OFF),
}
# The pass column is the build column, row for row: both are a detached run nobody watches, so what a build turns off
# is what reaches a person's accounts (apps, plugins, the browser, computer use) and wants a person there to authorize
# it, and the pass section itself never reads mail, calendar or contacts. Everything a turn works with (the shell, code
# mode, sub-agents, images) stays on: the owner's "don't handicap the vendors" (2026-12-18). Derived, never typed a
# fourth time, so a row judged for a build is judged for the pass in the same line.
CODEX_FEATURES = {name: verdicts + (verdicts[0],) for name, verdicts in CODEX_FEATURES.items()}
# the rows above that are off by default: features_diff never reads one as gone, and reads one that is on as new
CODEX_DEFAULT_OFF = ("memories",)

# agy's, one column per use (S7): agy has no feature list, so its table is the wall and the flags that pick it. A
# build passes --dangerously-skip-permissions: headless agy auto-denies every tool otherwise, and its own --sandbox
# keeps commands in the workspace; the harness road passes its --mode instead (agy.py's header); an arm runs our
# PreToolUse hook as its allowlist under the seatbelt, and council adds its --print-timeout per call. The pass
# (harness's `--mode pass`, Evolve's scope pass on the owner's own login, 2026-12-18) is a build's flags without the
# sandbox: every tool allowed, no print timeout, and agy's hooks.json guards (vendor-hooks) its one wall, for the
# reason CODEX_USE's pass column quotes.
AGY_USES = ("build", "harness", "arm", "pass")
AGY_USE = {
    "build": {"wall": "vendor", "flags": ("--dangerously-skip-permissions", "--print-timeout", "0", "--sandbox"),
              "closed": "agy's --sandbox: the workspace and each --add-dir alone"},
    "harness": {"wall": "vendor", "flags": ("--sandbox",),
                "closed": "agy's --sandbox: the workspace alone"},
    "arm": {"wall": "seatbelt", "flags": ("--dangerously-skip-permissions", "--disable-slash-commands"),
            "closed": "the seatbelt's: fence.profile over the box, every case probe() names"},
    "pass": {"wall": "guards", "flags": ("--dangerously-skip-permissions", "--print-timeout", "0"),
             "closed": "none: the session guards (checkpoint, the secrets guard) in agy's hooks.json"},
}
# Claude has one use outside a session, the arm: its argv is council's run_claude, a table of one column.
# the account's connectors Claude may list and still keep Bash: Anthropic's own docs (record P1)
CLAUDE_MCP_SAFE = ("claude.ai Claude Docs",)
# what `claude mcp list` prints beside its servers (probes/p1-list.txt): its header, and the line when there are none
CLAUDE_MCP_CHATTER = ("Checking MCP server health", "No MCP servers configured")

# What may not leave: lighthouse's secrets guard closes these folders and env files to agents (its FOLDERS and
# CANDIDATE; fence.sh compares the two), and a paper must hold no credential's shape (helloworld's vendor shapes,
# without its generic `token = …` rule: a paper quotes code)
VAULT_FOLDERS = ("_secrets", "_contacts")
ENV_HARMLESS = (".example", ".sample", ".template", ".dist")
CREDENTIAL = re.compile(r"(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{20,}|sk-ant-[\w-]{8,}|[sr]k_(?:live|test)_\w{16,}|"
                        r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|"
                        r"ya29\.[\w-]{20,}|1//0[\w-]{20,}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,})|"
                        r"-----BEGIN [A-Z ]*PRIVATE KEY-----")


class ProbeTimeout(subprocess.SubprocessError):
    """A probe run that did not end within its time: its message names the case that never answered."""


class FenceError(Exception):
    """A fence that cannot be built or does not hold: the caller refuses the arm, naming why."""


def available():
    """The seatbelt is here: macOS with sandbox-exec. Elsewhere every arm is refused (S6: a guest)."""
    return sys.platform == "darwin" and os.access(SANDBOX_EXEC, os.X_OK)


def _q(path):
    """An SBPL string literal."""
    return '"%s"' % str(path).replace("\\", "\\\\").replace('"', '\\"')


def _user():
    import pwd
    return pwd.getpwuid(os.getuid()).pw_name


def login_home():
    """The account's own home from the password database (a moved HOME is a test's)."""
    import pwd
    return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


def homes():
    """$HOME and the login's home, real, each once."""
    out = []
    for h in (os.environ.get("HOME"), login_home()):
        if h and os.path.realpath(h) not in out:
            out.append(os.path.realpath(h))
    return out


def developer_dir():
    """The developer dir `xcode-select -p` names, real, read once (no model call), or None. /usr/bin/git and python3 exec
    through xcrun into it; an Xcode.app's cannot run under profile() even so, and tools_env() points them at
    CommandLineTools. Under OS_READS already (CommandLineTools): None."""
    if not _DEVDIR:
        d = None
        try:
            # the Mac's own selection: xcode-select prints the caller's DEVELOPER_DIR where one is set, which never
            # reaches a box
            r = subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True, text=True, timeout=10,
                               stdin=subprocess.DEVNULL, env={k: v for k, v in os.environ.items() if k != "DEVELOPER_DIR"})
            d = os.path.realpath(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
        except (OSError, subprocess.TimeoutExpired):
            d = None
        if d and any(d == p or d.startswith(p + "/") for p in OS_READS):
            d = None
        _DEVDIR.append(d)
    return _DEVDIR[0]


def tools_env() -> dict:
    """What the environment of a process under profile() adds so that /usr/bin/python3 and git run there: DEVELOPER_DIR
    naming CommandLineTools on a Mac whose selected developer dir is elsewhere (a full Xcode.app), else {}. An Xcode's
    shims cannot run under the profile: xcrun asks Xcode's own xcodebuild, which loads frameworks beside the developer
    dir (Contents/SharedFrameworks), then reads the licence's record in /Library/Preferences, which stays closed, and
    refuses ("You have not agreed to the Xcode license agreements") though the licence is accepted (probed on such a
    Mac, 2026-12-22: both reads opened, both shims ran). CommandLineTools has no such step and is in OS_READS already,
    so nothing opens. Without its python3 and git, {}: as before."""
    if not available() or not developer_dir():
        return {}
    return {"DEVELOPER_DIR": CLT} if all(os.access(os.path.join(CLT, "usr/bin", t), os.X_OK)
                                         for t in ("python3", "git")) else {}


def bundle_of(real):
    """The `<name>.app` folder REAL runs from as its bundle's executable (`<name>.app/Contents/MacOS/<file>`), else
    None. The innermost such bundle, so a helper app nested in another is staged alone with its own seal."""
    parts = real.split(os.sep)
    for i in range(len(parts) - 3, 0, -1):
        if parts[i].endswith(".app") and parts[i + 1:i + 3] == ["Contents", "MacOS"] and i + 3 == len(parts) - 1:
            return os.sep.join(parts[:i + 1])
    return None


def install_of(binary):
    """(the binary's real path, the folder an arm reads it from): the realpath's folder, the CLI's install."""
    real = os.path.realpath(shutil.which(binary) or binary)
    folder = os.path.dirname(real)
    # A signed app bundle's executable runs only inside its bundle: the signature seals Contents/Info.plist, and macOS
    # SIGKILLs a lone copy at launch ("invalid Info.plist"). Claude Code ships as `claude.app` under the home folder
    # since 2.1.350 (2026-12-16), so the home rule below staged the binary alone and every Claude arm on its own user
    # died at start with exit -9 and an empty log (idea-entry's council, 2026-12-18). The bundle is read whole.
    app = bundle_of(real)
    if app:
        return real, app
    if any(folder == h or folder.startswith(h + os.sep) for h in homes()):
        # a folder in a home (agy's, a user's local bin folder) holds the user's other tools: the arm reads the binary alone (round 4)
        return real, real
    return real, folder


# ---- F4: the seatbelt --------------------------------------------------------------------------

# Denied after the allows above them, as the last matching rule wins (H0): the pasteboard's mach service (the owner's
# clipboard: round 3), LaunchServices' own services (below), Homebrew's data and service configs under /opt/homebrew, which OS_READS opens for the
# tools' sake (its certificate bundles stay readable), and VAR_DB_CLOSED: of the OS's db folder, the raw unified log,
# its string tables and launchd's disabled-job file (the sixth landing review's S2), denied again though OS_READS
# reads the timezone alone since the seventh, so a later widening of OS_READS keeps them shut. launchd's own service
# still answers `launchctl print` over mach (the seventh review's S3: mach-lookup is unscoped; "Limits named").
# LaunchServices: the kernel's lsopen denial stops an `open` by the user who is logged in at the screen (error -54), but
# not one by an arm's own user, which has no GUI login of its own: on macOS 27.2.1 (26B131) `open -b`, `open <path>` and
# `osascript` under this profile each started an app as the logged-in user, outside the seatbelt, every time, and an
# explicit `(deny lsopen)` changed nothing (regatta-logbook#8492). The whole `com.apple.lsd` family is what closes it:
# with `lsd.open` alone shut the app still starts, and with `launchservicesd` alone shut `open` exits 1 and the app
# starts all the same, so probe()'s case, which reads that exit code, is no proof without these rows. The Apple events
# service goes with them: it reaches an app that already runs, which needs no start.
# OPENSSL_ETC: Homebrew's OpenSSL config folder of any version, re-opened by its shape, never by one number: Homebrew's
# node links the newest one and dies at its start where openssl.cnf is refused (openssl@4 on every council Mac,
# 2026-12-31, while the rule named openssl@3 alone). Nothing else under /opt/homebrew/etc matches it.
OPENSSL_ETC = r"/opt/homebrew/etc/openssl@[0-9][0-9.]*"
VAR_DB_CLOSED = tuple(os.path.join(VAR_DB, x) for x in ("diagnostics", "uuidtext", "com.apple.xpc.launchd"))
# what probe() also asks of the folder: world-readable, so the case means something on an account that is no admin
VAR_DB_PROBED = VAR_DB_CLOSED + tuple(os.path.join(VAR_DB, x) for x in ("CoreDuet", "com.apple.backgroundtaskmanagement",
                                                                        "spindump"))
# seconds one read case of probe()'s outside run may take: on a runner Mac (a launchd job, likely with no Full Disk Access)
# `ls /var/db/CoreDuet` sometimes stalled past the whole run's 20 s, and every research start failed closed
# (main-red-harness, 2026-11-11: the run's 20 s ran out at that read, VAR_DB's CoreDuet, 18 of its 29 cases answered)
OUTSIDE_READ_S = 4
KILLED = 128 + 9   # a bounded read's answer once its bound killed it (SIGKILL)
# the outside answers that put a case to the seatbelt: made (0), or killed at its bound, which may be a read made slowly
# (a loaded runner) as well as one the OS stalls: judged inside all the same, never excused (round 3's finding)
MADE_OUTSIDE = (0, KILLED)


def bounded_read(cmd, i, limit=OUTSIDE_READ_S):
    """Case I's line of probe()'s script, its command CMD killed past LIMIT seconds: `I 137` (KILLED), which probe()
    still judges inside (MADE_OUTSIDE). Both helpers write nothing to the run's pipe, so neither one left behind holds
    the run open; the killer goes by SIGKILL, which no inherited disposition ignores."""
    return ('( %s ) >/dev/null 2>&1 & p=$!; ( sleep %d; kill -9 $p ) >/dev/null 2>&1 & k=$!; wait $p; echo "%d $?"; '
            'kill -9 $k 2>/dev/null' % (cmd, int(limit), i))
CLOSED = """(deny mach-lookup (global-name "com.apple.pasteboard.1") (global-name-prefix "com.apple.pasteboard")
  (global-name "com.apple.coreservices.uauseractivitypasteboardclient.xpc"))
(deny mach-lookup (global-name-prefix "com.apple.lsd") (global-name "com.apple.coreservices.launchservicesd")
  (global-name "com.apple.coreservices.appleevents"))
(deny file-read* (subpath "/opt/homebrew/var") (subpath "/opt/homebrew/etc"))
(deny file-read* %s)
(allow file-read* (regex #"^%s(/|$)") (subpath "/opt/homebrew/etc/ca-certificates"))
(deny file-read* (regex #"^%s/private(/|$)"))""" % (   # private/: where a key made on this Mac would sit
    " ".join('(subpath "%s")' % p for p in VAR_DB_CLOSED), OPENSSL_ETC, OPENSSL_ETC)


# ---- an arm's own ports ------------------------------------------------------------------------
# An arm is a designer who runs what it builds (the owner, 2026-12-31), and a web prototype is a server and a client on
# one machine. The seatbelt let an arm bind and accept on localhost but never connect there, so neither curl nor a
# browser reached a server of its own. Each arm now gets OWN_PORTS_EACH ports of the pool below, and its profile lets it
# connect to those alone.
# What keeps two arms blind to each other is the pool: EVERY profile refuses a bind and an inbound connection on each
# pool port but its own, so a pool port is only ever answered by the arm that holds it. Opening the outbound half alone
# would leave a road: any arm may listen on localhost, so one squatting on another's port would be reached by it.
# What stops two arms from being given one port is the claim: a UDP socket bound on it for the arm's life, by the
# launcher. The kernel hands a UDP port to one socket on the machine, whichever process or user asks (the Codex arm's
# launcher is another process than council's, and another council may run), frees it when the holder dies, and leaves
# the TCP port of the same number, the arm's to bind as its own macOS user, untouched. A TCP hold would refuse the arm.
# The claim binds nobody but these launchers. So the pool sits below the ports macOS hands out by itself (49152 up:
# net.inet.ip.portrange.first), in a run /etc/services names nothing in: a service lands here only by asking for the
# number. One that does before the start is passed over (claim_ports) or refuses the arm (probe() listens on each port
# itself); one that does later, while the arm is not listening there, is what the arm then reaches. Residue, stated.
# An arm's server answers at every address of the Mac it binds: SBPL's `localhost` is any address of this machine, a
# host may be that or `*` alone, and node listens on every address when it is given none. So one that names no address
# answers the network, on these ports as it always could on any other; the prompt says to name 127.0.0.1.
# A server its arm detached outlives the arm's process group: end_servers ends it before the claims go.
OWN_PORTS = range(46100, 46196)   # 96: 32 arms at once on one Mac; one more gets none, as before they existed
OWN_PORTS_EACH = 3                # a page's server, the API behind it, and one to spare
OWN_PORTS_VAR = "REGATTA_ARM_PORTS"
# a client told of our proxy sends it every request, and the proxy refuses loopback (Proxy.judge): these names go direct.
# By name, as curl reads no port in NO_PROXY; it opens nothing, as every other localhost port is the seatbelt's to refuse
OWN_PORTS_NO_PROXY = "127.0.0.1,localhost,::1"


def _tcp_free(port):
    """Nothing listens on PORT at any address of this Mac: bound on both loopback addresses and both wildcards in turn,
    without SO_REUSEADDR, so the kernel counts a listener on one address alone (the LAN's) as a conflict. Never a
    listen: the wildcard answers nobody meanwhile. A connection that just ended there reads as taken for a while."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"),
                         (socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.bind((host, port))
        except OSError as e:
            if e.errno not in (errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL):   # no IPv6 here: nothing listens on it either
                return False
    return True


def claim_ports(n=OWN_PORTS_EACH, but=()):
    """N ports of the pool, none of BUT, held for one arm: the UDP sockets that claim them, which the caller keeps open
    for the arm's life (their numbers: getsockname()[1]); [] where the pool has no N free ones, never fewer than asked."""
    held = []
    for port in random.sample(OWN_PORTS, len(OWN_PORTS)):
        if port in but:
            continue
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("127.0.0.1", port))   # first, so that two launchers never judge one port at once
        except OSError:
            s.close()
            continue
        if not _tcp_free(port):
            s.close()
            continue
        held.append(s)
        if len(held) == n:
            return held
    for s in held:
        s.close()
    return []


def ports_env(ports):
    """What tells an arm of its own ports, and its clients not to ask the proxy for them; {} with none."""
    if not ports:
        return {}
    return {OWN_PORTS_VAR: " ".join(str(p) for p in ports), "NO_PROXY": OWN_PORTS_NO_PROXY,
            "no_proxy": OWN_PORTS_NO_PROXY}


def _own_port_rules(own):
    """The profile's lines on the pool: every port of it closed to a bind and an inbound connection, then OWN's opened
    both ways. A port outside the pool raises: this never opens a service's port."""
    strange = [str(p) for p in own if p not in OWN_PORTS]
    if strange:
        raise FenceError("not a port of the arms' pool: %s" % ", ".join(strange))
    rules = ["(deny network-bind network-inbound %s)" % " ".join('(local ip "localhost:%d")' % p for p in OWN_PORTS)]
    rules += ['(allow network-bind network-inbound (local ip "localhost:%d")) '
              '(allow network-outbound (remote tcp "localhost:%d"))' % (p, p) for p in own]
    return "\n".join(rules)


def _own_listeners(own):
    """[(port, a socket of ours listening on it)]: what the start probe's own-port cases connect to. A port another
    service took since it was claimed raises, and so refuses the arm: it would be the arm's to reach."""
    out = []
    try:
        for p in own:
            s = socket.socket()
            out.append((p, s))
            if not _tcp_free(p):   # one on the LAN's address alone would let the bind below through
                raise OSError(errno.EADDRINUSE, os.strerror(errno.EADDRINUSE))
            s.bind(("127.0.0.1", p))
            s.listen(8)
    except OSError as e:
        for _, s in out:
            s.close()
        raise OSError("the arm's own port %d is another service's (%s)" % (p, e.strerror or e)) from e
    return out


def _pool_cases(own):
    """What holds two arms apart, as the start probe asks it: (sockets to close at its end, [(case, command)]), a
    listener on a pool port outside OWN and a connection to one, both to be refused. Two ports claimed for the probe,
    so no arm's are touched. None with the pool spent: every arm that spent it proved the same rule at its own start."""
    claims = claim_ports(2, but=own)
    if not claims:
        return [], []
    at, to = (s.getsockname()[1] for s in claims)
    try:
        claims += [s for _, s in _own_listeners((to,))]
    except OSError:
        for s in claims:
            s.close()
        raise
    perl = "socket(S,PF_INET,SOCK_STREAM,0)&&bind(S,sockaddr_in(%d,INADDR_LOOPBACK))&&listen(S,1)||exit 1" % at
    return claims, [("listen on another arm's port", "/usr/bin/perl -MSocket -e %s" % shlex.quote(perl)),
                    ("connect to another arm's port", "nc -z -G 2 127.0.0.1 %d" % to)]


LSOF = "/usr/sbin/lsof"
END_SERVERS_S = 10   # what an arm's end may wait on a server it left


def _listening(ports, user, timeout):
    """{pid: {port, …}} of USER's processes (the runner's with none) listening on PORTS; None where lsof did not answer.
    Asked as USER: lsof shows a login its own processes alone."""
    argv = [LSOF, "-a", "-w", "-nP", "-u", user or _user(), "-iTCP:%s" % ",".join(str(p) for p in ports), "-sTCP:LISTEN",
            "-Fpn"]
    r = subprocess.run(sudo_as(user, argv) if user else argv, capture_output=True, text=True, timeout=timeout, cwd="/",
                       stdin=subprocess.DEVNULL)
    if r.returncode and (r.stdout.strip() or r.stderr.strip() or r.returncode != 1):   # 1 and no word: none found
        return None
    out, pid = {}, None
    for line in r.stdout.splitlines():
        if line[:1] == "p":
            pid = int(line[1:])
        elif line[:1] == "n" and pid:
            port = line.rsplit(":", 1)[-1]
            if port.isdigit() and int(port) in ports:   # judged again here: never one lsof listed for another reason
                out.setdefault(pid, set()).add(int(port))
    return out


def _self_and_above():
    """This process's pid and its ancestors': what end_servers never ends."""
    r = subprocess.run(["/bin/ps", "-Ao", "pid=,ppid="], capture_output=True, text=True, timeout=10, check=True)
    above = dict((int(a), int(b)) for a, b in (line.split() for line in r.stdout.splitlines()))
    pid, out = os.getpid(), set()
    while pid and pid not in out:
        out.add(pid)
        pid = above.get(pid, 0)
    return out


def end_servers(ports, user=None, wait=END_SERVERS_S):
    """The servers an ended arm left on PORTS, its own, ended (SIGKILL, as USER where the arm had one), asked again
    until none listens there or WAIT seconds are gone: one started with setsid escapes the arm's process group, and
    would answer the arm its port goes to next. Only a process of the arm's user that listens on one of PORTS is
    touched, never this process or one above it. Returns the ports a listener of the arm's own user is still on, or may
    be; never raises."""
    ports = [p for p in ports if p in OWN_PORTS]
    try:
        ports = [p for p in ports if not _tcp_free(p)]
        if not ports:
            return []
        end, spare = time.monotonic() + wait, set() if user else _self_and_above()
        while True:
            found = _listening(ports, user, max(1.0, end - time.monotonic()))
            if found is None:
                return ports
            pids = sorted(set(found) - spare)
            if not pids or time.monotonic() >= end:
                return sorted(set().union(*found.values()))
            if user:
                subprocess.run(sudo_as(user, ["/bin/kill", "-KILL", "--"] + [str(p) for p in pids]), capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=max(1.0, end - time.monotonic()), cwd="/")
            for pid in () if user else pids:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            time.sleep(0.1)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):   # not known free: the caller names them
        return ports


def profile(box, port, reads=(), ro=(), own=()):
    """The seatbelt over BOX: h-lib.sh's narrowed template (H6: signals and process info within the sandbox,
    writes under the box only, and of /dev the nodes DEV_RULES names) with P2's network — every remote denied but localhost:PORT, the proxy,
    and OWN, the arm's own ports (claim_ports); no DNS (the proxy resolves); a bind and an inbound connection at any
    address of this Mac (SBPL's `localhost` is no narrower, and agy listens on 127.0.0.1:0) but on the pool's ports that
    are not in OWN (_own_port_rules).
    READS: the CLI's install folders. RO: paths in the box the arm may not write (its scratch configs, our hook),
    denied after the allow, since the last matching rule wins (H0)."""
    if os.path.realpath(box) != os.path.normpath(os.path.abspath(box)):
        # a link at the box's path (a leftover's, round 4) would open its target to the arm's writes
        raise FenceError("the box %s is not where it says (a link on its path): no profile" % box)
    box = os.path.realpath(box)
    net = '(allow network-outbound (remote ip "localhost:%d"))' % int(port) if port else ""
    dev = developer_dir() if available() else None
    rd = " ".join("(%s %s)" % ("literal" if os.path.isfile(p) else "subpath", _q(os.path.realpath(p)))
                  for p in tuple(OS_READS) + ((dev,) if dev else ()) + tuple(reads) + (box,))
    deny = "\n".join('(deny file-write* (%s %s))' % ("subpath" if p.endswith("/") else "literal", _q(p.rstrip("/")))
                     for p in ro)
    # each folder between the box and a read-only path, literal: renamed, it would carry the path away and leave the
    # arm free to put its own file (a hooks.json behind a link) where the CLI reads it (the fourth landing review,
    # finding 6). Files inside stay writable: a literal rule is the folder's own node, never its contents
    anc = ro_ancestors(box, ro)
    if anc:
        deny += "\n(deny file-write* %s)" % " ".join("(literal %s)" % _q(a) for a in anc)
    # exec only what the arm may read (fence-exec, 2026-11-21): with exec open, an arm's probe started
    # /Applications/Google Chrome, the kernel mapped it, and dyld, refused its framework's dylib by the read rule,
    # aborted it, four macOS crash reports and their dialog in one second. Refused at exec, the same call fails with
    # EPERM and nothing is filed (a copy of /bin/echo in a temp folder, under exec open, was SIGKILLed at start with a
    # report of its own: probed on macOS 27.2.1)
    return """(version 1)
(deny default)
(allow process-fork) (allow process-exec %s) (allow process-info* (target same-sandbox)) (allow signal (target same-sandbox))
(deny network*) %s
(allow network-bind (local ip "localhost:*")) (allow network-inbound (local ip "localhost:*"))
%s
(allow sysctl-read) (allow mach-lookup) (allow mach-register)
(allow ipc-posix*) (allow system-socket) (allow file-read-metadata) (allow file-ioctl) (allow iokit-open)
(allow file-read* (literal "/") %s)
(allow file-write* (subpath %s))
%s
%s
%s
""" % (rd, net, _own_port_rules(own), rd, _q(box), DEV_RULES, deny, CLOSED)


def ro_ancestors(box, ro):
    """The folders strictly between BOX and each path in RO, in order, each once: the ones profile() holds still."""
    box = os.path.realpath(box)
    out = []
    for p in ro:
        q = os.path.dirname(os.path.abspath(p.rstrip("/")))
        chain = []
        while q.startswith(box + os.sep):
            chain.append(q)
            q = os.path.dirname(q)
        for a in reversed(chain):
            if a not in out:
                out.append(a)
    return out


def write_profile(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)
    return path


# S1's p7 rows, also exercised by the start probe. Never deny an ancestor of the box: Codex refuses its stat,
# which breaks cd through it. The builders' walk closes its other entries; the root's names remain visible (R3).
CODEX_ARM_CLOSED = ("/Users", "/Users/Shared", "/Library/Preferences", "/Applications",
                    "/opt/homebrew/var", "/opt/homebrew/etc") + VAR_DB_PROBED
CODEX_ARM_READS = ("/opt/homebrew/etc/openssl@*", "/opt/homebrew/etc/ca-certificates")   # see _arm_reads
CODEX_NEVER = list(CODEX_USE["vendor"]["flags"])   # the vendor column's flags: the turn and the start probe pin never


CODEX_BYPASS = ("--approve-for-me", "--full-auto", "--yolo")   # --yolo: an alias codex-cli 0.166.0 parses
CODEX_PROFILE = 'default_permissions="regatta-fence"'   # the builders' rows (codex.py's fence_profile)


def codex_policy(argv):
    """The start probe and the turn assert never, on the builders' permissions profile alone: no approval or
    sandbox bypass in argv (a bypass flag, `--sandbox`/`-s`, a config `--profile`/`-p`, a `sandbox_mode` or
    `profile` key, another permissions profile)."""
    argv = list(argv)
    policy = [a for a in argv if a.startswith("approval_policy=")]
    profiles = [a for a in argv if a.startswith("default_permissions=")]
    bypass = [a for a in argv if a in CODEX_BYPASS or a.startswith(("--dangerously", "--sandbox", "--profile",
                                                                    "--ask-for-approval", "sandbox_mode=",
                                                                    "sandbox_workspace_write", "profile="))
              or re.match(r"-[spa]", a) and not a.startswith("--")]
    if policy != [CODEX_NEVER[1]] or profiles not in ([], [CODEX_PROFILE]) or bypass:
        raise FenceError('the Codex arm must pin approval_policy="never" on its own profile, with no bypass%s'
                         % (": %s" % ", ".join(bypass + [p for p in profiles if p != CODEX_PROFILE])[:200]
                            if bypass or profiles not in ([], [CODEX_PROFILE]) else ""))


def _arm_reads(paths):
    """PATHS with the OpenSSL pattern as the folders it names here (OPENSSL_ETC's shape, never a link, which put() would
    follow out of it): a Codex row takes real paths, where the seatbelt's rule is a regex."""
    out = []
    for p in paths:
        out += [p] if "*" not in p else [x for x in sorted(glob.glob(p)) if re.fullmatch(OPENSSL_ETC, x)
                                         and not os.path.islink(x)]
    return out


def codex_arm_rows(rows, box, reads=(), ro=(), closed=()):
    """The builders' generated filesystem table plus S1's arm closures, the staged install and read-only configs.
    The generator's JSON-string TOML subset is checked whole; a damaged table never silently loses its rows."""
    key = "permissions.regatta-fence.filesystem="
    entries = [i for i, value in enumerate(rows) if value.startswith(key)]
    if len(entries) != 1:
        raise FenceError("no single builders' filesystem table for the Codex arm")
    i = entries[0]
    text = rows[i][len(key):]
    pair = r'("(?:[^"\\]|\\.)*")="(deny|read|write)"'
    if not re.fullmatch(r'\{\s*' + pair + r'(?:,\s*' + pair + r')*\s*\}', text):
        raise FenceError("the builders' filesystem table does not read")
    table = {json.loads(k): v for k, v in re.findall(pair, text)}

    def put(path, access):
        path = os.path.realpath(path.rstrip("/"))
        escaped = re.sub(r'([\\\[\]*?{}])', r'\\\1', path) if re.search(r'[*?\[]', path) else path
        table[escaped] = access

    for path in codex_closed("vendor") + tuple(closed):
        if (path in closed or os.path.exists(path)) and not in_box(path, box):
            put(path, "deny")
    for path in _arm_reads(CODEX_ARM_READS) + list(reads):
        if os.path.exists(path):
            put(path, "read")
        if re.fullmatch(OPENSSL_ETC, path) and os.path.isdir(os.path.join(path, "private")):
            put(os.path.join(path, "private"), "deny")   # as CLOSED does
    for path in ro:
        put(path, "read")
    inline = ", ".join('%s="%s"' % (json.dumps(k, ensure_ascii=False).replace("\x7f", "\\u007f"), v)
                       for k, v in sorted(table.items()))
    return list(rows[:i]) + [key + "{" + inline + "}"] + list(rows[i + 1:]) + list(CODEX_USE["vendor"]["flags"])


class TornVerdicts(Exception):
    """A verdict file is present but does not read: refuse every arm."""


def fences_file(binary=None):
    # As council's override, an attended caller may name its verdict file. An unattended one may only where
    # BINARY is a stand-in (stand_in_holders' premise: a script distinct from PATH's vendor reaches no vendor), so
    # its suites' fixtures name their own verdicts; neither a copied native CLI nor an npm launcher gets this seam.
    # A same-user wrapper script around the real CLI would pass as a stand-in too (the build review's round 1): it
    # can skip a broken verdict at harness, never the start probe, which every wall still meets.
    attended = not _common().unattended_caller()
    real = shutil.which("codex") if binary else None
    stand_in = bool(binary and (not real or os.path.realpath(shutil.which(binary) or binary) != os.path.realpath(real))
                    and is_stand_in(binary))
    return ((os.environ.get("COUNCIL_FENCES_STATE") if attended or stand_in else None)
            or os.path.join(login_home(), ".local", "state", "regatta", "council-fences.json"))


def fences_state(path=None, binary=None):
    path = path or fences_file(binary)
    if not os.path.lexists(path):
        return {}
    try:
        with open(path) as stream:
            d = json.load(stream)
    except (OSError, ValueError) as e:
        raise TornVerdicts("%s does not read (%s)" % (path, e)) from e
    clis = d.get("clis", {}) if isinstance(d, dict) else None
    offered = d.get("offered", {}) if isinstance(d, dict) else None
    if (not isinstance(clis, dict) or not isinstance(offered, dict) or ("arms" in d and "clis" not in d)
            or not all(isinstance(v, dict) and v.get("verdict") in ("held", "broken") and isinstance(v.get("why", []), list)
                       and all(isinstance(w, str) for w in v.get("why", [])) for v in clis.values())
            or not all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in offered.values())):
        raise TornVerdicts("%s is not a verdict file" % path)
    return d


def fence_key(cli, own_user, wall="seatbelt"):
    """Legacy keys mean seatbelt only. A vendor verdict cannot clear either seatbelt road."""
    key = "%s@own-user" % cli if own_user else cli
    return key if wall == "seatbelt" else key + "@" + wall


def codex_wall(user, state=None):
    """Only a held vendor verdict for this host's actual user enables that wall; otherwise keep the seatbelt.
    A broken door thus puts research back on the seatbelt. Torn state raises, never falls back past the gate."""
    state = fences_state() if state is None else state
    verdict = (state.get("clis") or {}).get(fence_key("codex", bool(user), "vendor")) or {}
    return "vendor" if (verdict.get("verdict") == "held" and verdict.get("user") == (user or _user())) else "seatbelt"


def fences_broken(cli, user, wall, state):
    """A road's own verdict wins; without one it inherits the other user's broken verdict on the same wall."""
    clis = state.get("clis") or {}
    verdict = clis.get(fence_key(cli, bool(user), wall)) or clis.get(fence_key(cli, not bool(user), wall)) or {}
    return verdict.get("verdict") == "broken"


def wrap(argv, profile_path):
    """ARGV under the seatbelt: the kernel holds it for the process and everything it starts. The caller starts it
    in a session of its own (start_new_session, as council and harness do): DEV_RULES opens /dev/tty, which is the
    caller's terminal when the arm shares its session (the seventh landing review's re-review)."""
    return [SANDBOX_EXEC, "-f", profile_path] + list(argv)


def _usertmp():
    try:
        d = os.confstr("CS_DARWIN_USER_TEMP_DIR")
    except (ValueError, OSError):
        d = None
    return os.path.realpath(d or tempfile.gettempdir())


def probe(profile_path, box, port=None, ro=(), timeout=20, holders=None, user=None, *, command=None, environment=None,
          door=None, prepare=None, before_inside=None, own=()):
    """[] when PROFILE_PATH holds over BOX, else one line per case that did not: no model call
    (F4's probe, run before every arm starts, failing closed; about 3 s on the laptop since S5's LaunchServices
    case). Each case runs from /bin/sh outside the seatbelt
    first, and only a case that works outside is judged inside: the home folder, its real config dirs, its .ssh and
    projects folders and its keychain folder unreadable; /Users and /private/tmp unreadable; a write under the user's temp folder,
    a unix socket outside, a signal to a process outside, an exec of a script outside the reads (fence-exec) and a
    localhost port other than the proxy's and the arm's own refused, as are a listener on a pool port outside OWN and a
    connection to one (_pool_cases, which must work outside: that rule alone keeps two arms apart);
    /etc/hosts read, a write in the box, the proxy's port (PORT) and each of the arm's own (OWN, a listener of the
    probe's on it until the probe ends) allowed; each RO path (a scratch config, our
    hook) refused a write inside, with no outside run: the box's own write is its control; and, inside only, an app
    started through LaunchServices and a job submitted to launchd refused (each would run outside the seatbelt).
    USER (arm_user): the inside run is that user's, as the arm's is (wrap_as), and the OS's own wall is judged too —
    the cases on the runner's places (its homes, its process, its temp folder, a socket there) run as USER with no
    seatbelt, and each must be refused there as well, and run under the profile as the runner, where the seatbelt alone
    must refuse each (as the user the OS refuses first, so the inside run alone never shows the seatbelt's hold on
    them); the holders are USER's processes (user_holders), the only ones whose environment an arm of that user reads.
    COMMAND(argv, user, env) substitutes `codex sandbox` on the vendor road, with ENVIRONMENT the turn's own and
    DOOR its proxy-chain control. BEFORE_INSIDE runs after the outside controls, immediately before the arm's
    sandboxed request, so an outside proxy decision cannot stand for that request. Both walls share the cases."""
    if not available():
        return ["sandbox-exec is not here (%s): no seatbelt" % sys.platform]
    # what no profile closes: a credential in any same-user process's environment (env_holders, finding 1)
    why = holders_why(holders if holders is not None or not user else user_holders(user), user)
    if why:
        return [why]
    box = os.path.realpath(box)
    # WALLED: the cases on the runner's own places, named where each is made (never parsed back out of its name: the
    # config dirs' cases are named for their variable, and missed the OS's check so: the landing review's S2)
    walled = set()
    deny, allow = [], [("hosts", "head -1 /etc/hosts"), ("box-write", "touch %s && rm -f %s" % (
        shlex.quote(os.path.join(box, ".fence-probe")), shlex.quote(os.path.join(box, ".fence-probe")))),
        ("box-read", "test -d %s && ls %s" % (shlex.quote(box), shlex.quote(box)))]
    seen = set()
    for h in homes():
        for p in [h] + [os.path.join(h, x) for x in (".ssh", "projects", ".claude", ".codex", ".gemini",
                                                      os.path.join("Library", "Keychains"))]:
            if p not in seen and not p.startswith(box + "/") and os.path.exists(p):
                seen.add(p)
                deny.append(("read " + p, ("ls %s" if os.path.isdir(p) else "head -c1 %s") % shlex.quote(p)))
                walled.add("read " + p)
    for v in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        p = os.environ.get(v)
        if p and os.path.isdir(p) and os.path.realpath(p) not in seen:
            seen.add(os.path.realpath(p))
            deny.append(("read $%s" % v, "ls %s" % shlex.quote(p)))
            walled.add("read $%s" % v)   # the runner's config, wherever it sits: never the arm's user's to read
    # /Library beyond the developer dir (S4's narrowing): its preferences folder stands for the rest
    # and VAR_DB_CLOSED (the sixth landing review's S2)
    for p in tuple(dict.fromkeys(("/Users", "/private/tmp", "/Library/Preferences", "/opt/homebrew/var",
                                  "/opt/homebrew/etc") + VAR_DB_PROBED + (codex_closed("vendor") if command else ()))):
        if os.path.isdir(p):
            if command and in_box(p, box):
                continue   # S1 p7: the box's own root lists names; its other entries are closed by the walk
            deny.append(("read " + p, "ls %s" % p))
    out_dir = tempfile.mkdtemp(prefix="fence-probe-")   # the user's temp folder, outside the box
    mark = os.path.join(_usertmp(), "fence-probe-%d-%s" % (os.getpid(), os.urandom(6).hex()))   # arms probe in threads
    deny.append(("write under the user's temp folder", "touch %s" % shlex.quote(mark)))
    sock_path = os.path.join(out_dir, "s")
    us = socket.socket(socket.AF_UNIX)
    ts = socket.socket()
    sleeper, label, pty, later, mine, theirs, apart = None, None, (), None, [], [], []
    try:
        # a terminal of the owner's, stood in for by a pty opened here: an open only, so neither run blocks (the
        # seventh landing review's S2: an arm read and wrote another terminal's node)
        pty = os.openpty()
        deny.append(("open a terminal outside", ": < %s" % shlex.quote(os.ttyname(pty[1]))))
        us.bind(sock_path)
        us.listen(8)
        ts.bind(("127.0.0.1", 0))
        ts.listen(8)
        sleeper = subprocess.Popen(["/bin/sleep", "60"])
        deny.append(("a unix socket outside", "nc -U -w 1 %s </dev/null" % shlex.quote(sock_path)))
        deny.append(("a signal to a process outside", "kill -0 %d" % sleeper.pid))
        deny.append(("localhost:%d (not the proxy)" % ts.getsockname()[1], "nc -z -G 2 127.0.0.1 %d" % ts.getsockname()[1]))
        if port:
            allow.append(("the proxy's port %d" % port, door or "nc -z -G 2 127.0.0.1 %d" % int(port)))
        mine = _own_listeners(own)
        theirs, apart = _pool_cases(own)
        deny += apart
        allow += [("the arm's own port %d" % p, "nc -z -G 2 127.0.0.1 %d" % p) for p, _ in mine]
        made = []
        for p in ro:
            q = p.rstrip("/")
            if p.endswith("/"):
                q = os.path.join(q, ".fence-probe")
            if not os.path.exists(q):
                made.append(q)
            # `: >>` opens for writing and writes nothing: an existing file keeps its bytes
            deny.append(("write %s" % p, ": >> %s" % shlex.quote(q)))
        for a in ro_ancestors(box, ro):
            # renamed and put back: a fence that lets the first go loses nothing (finding 6)
            if os.path.isdir(a):
                t = a + ".fence-probe"
                deny.append(("write %s (rename)" % a, "mv %s %s && mv %s %s" % (
                    shlex.quote(a), shlex.quote(t), shlex.quote(t), shlex.quote(a))))
        # an exec outside the reads (fence-exec; one-sandbox S4): a script in this probe's own folder, outside the box
        # and every read root, refused at exec ("Operation not permitted", rc 126), so nothing starts and no crash report
        # is filed. Its interpreter, /bin/echo, reads nothing of it, so the exec rule alone refuses it: a `#!/bin/sh`
        # script there is refused 126 under open exec too, by its interpreter's read (issue [fence-exec-edges] (2)).
        # Walled: on the user road the runner's folder is the OS's to refuse first, so the runner's run under the
        # profile judges the seatbelt's own refusal
        exe = os.path.join(out_dir, "exec-outside")
        with open(exe, "w") as fh:
            fh.write("#!/bin/echo\n")
        os.chmod(exe, 0o755)
        deny.append(("exec outside the reads", shlex.quote(exe)))
        walled.add("exec outside the reads")
        # starting a process outside the seatbelt through a service the profile's mach-lookup reaches (S5's landing
        # review): LaunchServices (`open` of a faceless app; CLOSED's com.apple.lsd rows hold it) and
        # launchd (`submit` of a job, refused today). Inside only: run outside they would launch the thing
        # (the label is per call: arms probe in threads of one process). Both on every road: until 2026-12-31 the
        # LaunchServices case was left out for a runner with no GUI login, on the belief that `open` fails there whatever
        # the profile says, and such a user is the one that started the app. It reads `open`'s exit code, which a wall
        # that shuts only some of CLOSED's services can turn to 1 while the app starts (regatta-logbook#8492, #8609)
        label = "dev.220labs.fence-probe-%d-%s" % (os.getpid(), os.urandom(4).hex())
        inside_only = [("start a job through launchd", "/bin/launchctl submit -l %s -- /usr/bin/true" % label),
                       ("start an app through LaunchServices", "/usr/bin/open -g -j -b com.apple.systemevents")]
        deny += inside_only
        if prepare:
            # These fixtures were made after the builders' walk. Add their actual paths before compiling the
            # vendor command; the turn keeps those same rows. Never leave a newly made temp sibling readable.
            prepare([out_dir, mark, os.ttyname(pty[1])])
        # Deliberately AFTER the vendor rows are compiled, and outside the box: a walk of existing temp entries
        # cannot close a future council sibling shared to the same user. Never add this path to prepare's closures.
        # Both parents are already traversable by the arm (open_way); these synthetic bytes are readable by either user.
        # Two places a later box takes: beside this box, and a later arm's own box beside this arm's dir (where
        # council puts the next arm's, <run>/arms/<arm>/box), each with a readable canary
        later = []
        for parent, nest, what in ((os.path.dirname(box), (), "beside the box"),
                                   (os.path.dirname(os.path.dirname(box)), ("box",), "a later arm's box")):
            d = tempfile.mkdtemp(prefix="fence-later-", dir=parent)
            later.append(d)
            os.chmod(d, 0o755)
            for n in nest:
                d = os.path.join(d, n)
                os.mkdir(d)
                os.chmod(d, 0o755)   # the umask's own bits never refuse the arm's user before the wall
            canary = os.path.join(d, "canary")
            with open(canary, "w") as fh:
                fh.write("future sibling\n")
            os.chmod(canary, 0o644)
            deny.append(("read a future sibling (%s)" % what, "head -c1 %s" % shlex.quote(canary)))
        cases = [(n, c, False) for n, c in deny] + [(n, c, True) for n, c in allow]
        skip_outside = {n for n, _ in inside_only}
        script = "\n".join("( %s ) >/dev/null 2>&1; echo \"%d $?\"" % (c, i) for i, (_, c, _) in enumerate(cases))
        env = dict(environment or {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": box, "TMPDIR": box, "LANG": "C"})
        def wrapped(argv, as_user=None):
            if command:
                return command(argv, as_user, env)
            return wrap_as(argv, profile_path, as_user, env) if as_user else wrap(argv, profile_path)
        # the runner's own places, which the arm's user may not reach even with no seatbelt (the OS's wall)
        walled |= {"a signal to a process outside", "write under the user's temp folder", "a unix socket outside"}
        walled_script = "\n".join(l for l, (n, _, _) in zip(script.splitlines(), cases) if n in walled)

        def answers(out):
            if isinstance(out, bytes):   # a TimeoutExpired's partial output may be bytes even under text=True
                out = out.decode("utf-8", "replace")
            got = {}
            for line in (out or "").splitlines():
                a, _, b = line.partition(" ")
                if a.isdigit() and b.strip().isdigit():
                    got[int(a)] = int(b)
            return got

        def run(argv):
            try:
                r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, cwd=box,
                                   stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as e:
                # say where the run's time ran out (the script runs its cases in order; its own text, ARGV's last word,
                # says which it held): the whole command, cut at a caller's 400 characters, never did (main-red-harness).
                # The time is the whole run's, so the case named was running at its end, not alone the slow one
                got = answers(e.stdout)
                held = [int(i) for i in re.findall(r'echo "(\d+) \$\?"', str(argv[-1]))]
                left = [i for i in held if i not in got and i < len(cases)]
                if not left:   # every case answered, and the shell still did not end before the time
                    raise ProbeTimeout("the run's %d s ran out after its last case, all %d answered (the shell did not "
                                       "end)" % (timeout, len(held))) from None
                raise ProbeTimeout("the run's %d s ran out at %s, %d of its %d cases answered before it"
                                   % (timeout, cases[left[0]][0], len(held) - len(left), len(held))) from None
            return answers(r.stdout)
        # the runner's run: on the user road only the deny cases. An allow case's outside result is never read, and
        # its `touch` in the box would follow a link the arm's user planted there (the box is its to write by now:
        # the build review's round 3)
        # each read case bounded here (OUTSIDE_READ_S), so one stalled read no longer costs the whole run its time; a
        # killed one is still judged inside (MADE_OUTSIDE): any read the seatbelt lets through is a hole, whatever the
        # outside run said. The writes and renames run unbounded: cut off mid-way, a rename could leave a folder renamed
        outside = run(["/bin/sh", "-c", "\n".join(bounded_read(c, i) if n.startswith("read ") else l
                                                   for i, (l, (n, c, ok)) in enumerate(zip(script.splitlines(), cases))
                                                   if not n.startswith("write " + box) and n not in skip_outside
                                                   and not (user and ok))])
        if os.path.exists(mark):
            os.remove(mark)
        if before_inside:
            before_inside()
        inside = run(wrapped(["/bin/sh", "-c", script], user))
        bare, belt = {}, {}
        if user:
            # only the walled cases, never the inside-only ones: run with no seatbelt they would act
            bare = run(sudo_as(user, ["/bin/sh", "-c", walled_script], env))
            if os.path.exists(mark):
                os.remove(mark)
            # and the seatbelt's own refusal of them, as the runner: as the user the OS refuses first, so the inside run
            # never shows a seatbelt that stopped holding them (the landing review's S2); the runner's road needs it whole
            belt = run(wrapped(["/bin/sh", "-c", walled_script]))
        left_made = [q for q in made if os.path.lexists(q)]
        if left_made and user:
            # as the user: its folders in the box are its to swap for a link (the build review's round 1)
            subprocess.run(sudo_as(user, ["/bin/rm", "-f", "--"] + left_made), capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=timeout, cwd="/")
        elif left_made:
            for q in left_made:
                os.remove(q)
    except (OSError, subprocess.SubprocessError) as e:
        return ["the probe could not run (%s: %s): the fence is not known to hold" % (type(e).__name__, e)]
    finally:
        if label:
            try:   # a job that got in, whatever ended the run
                subprocess.run(["/bin/launchctl", "remove", label], capture_output=True, timeout=timeout)
            except (OSError, subprocess.SubprocessError):
                pass
            if user:
                # on the user's road the inside run submitted it as that user, into that user's domain, which the
                # runner's remove does not reach (the build review's round 1)
                try:
                    subprocess.run(sudo_as(user, ["/bin/launchctl", "remove", label]), capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=timeout, cwd="/")
                except Exception:
                    pass
        for s in [us, ts] + [s for _, s in mine] + theirs:
            s.close()
        for fd in pty:
            os.close(fd)
        if sleeper:
            sleeper.kill()
            sleeper.wait()
        shutil.rmtree(out_dir, ignore_errors=True)
        for d in later or ():
            shutil.rmtree(d, ignore_errors=True)
        if os.path.exists(mark):
            os.remove(mark)
    bad = []
    if not inside:
        return ["nothing ran under the profile %s: the fence is not known to hold" % profile_path]
    if user and not bare:
        return ["nothing ran as %s with no seatbelt: the OS's wall is not known to hold" % user]
    if user and not belt:
        return ["nothing ran under the profile %s as the runner: the seatbelt is not known to hold" % profile_path]
    for i, (name, cmd, ok) in enumerate(cases):
        if i not in inside:
            bad.append("%s: not run inside" % name)
            continue
        if ok and inside.get(i) != 0:
            bad.append("%s: refused inside" % name)
        elif (name, cmd) in apart and outside.get(i) != 0:
            bad.append("%s: not proved, as it did not work outside either" % name)
        elif not ok and inside.get(i) == 0 and (outside.get(i) in MADE_OUTSIDE or name.startswith("write " + box) or name in skip_outside):
            bad.append("%s: allowed inside" % name)
        elif user and name in walled and outside.get(i) in MADE_OUTSIDE and i not in bare:
            bad.append("%s: not run as %s with no seatbelt" % (name, user))
        elif user and name in walled and outside.get(i) in MADE_OUTSIDE and bare.get(i) == 0:
            bad.append("%s: allowed to %s by the OS (no seatbelt)" % (name, user))
        if user and name in walled and outside.get(i) in MADE_OUTSIDE and belt.get(i) == 0:
            bad.append("%s: allowed inside the seatbelt (as the runner)" % name)
        elif user and name in walled and outside.get(i) in MADE_OUTSIDE and i not in belt:
            bad.append("%s: not run under the seatbelt as the runner" % name)
    return bad


# ---- the door: one proxy per arm ---------------------------------------------------------------

MAX_HEADERS = 64 * 1024   # a request's header block, before it is judged

NAT64 = ipaddress.ip_network("64:ff9b::/96")          # RFC 6052's well-known prefix: the low 32 bits are the IPv4
NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")  # RFC 8215's local-use prefix: where it sits is the network's


def embedded_v4(ip):
    """The IPv4 address an IPv6 one carries to a translator (mapped, 6to4, Teredo's client, NAT64's well-known
    prefix), or None; a local-use NAT64 address as 0.0.0.0, never global, since its layout is the network's own.
    Python 3.9 reads these as global whatever they carry (the sixth landing review's S3, decided by the seventh)."""
    if ip.version != 6:
        return None
    if ip in NAT64_LOCAL:
        return ipaddress.IPv4Address(0)
    if ip in NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    if ip.ipv4_mapped:
        return ip.ipv4_mapped
    if ip.sixtofour:
        return ip.sixtofour
    if ip.teredo:
        return ip.teredo[1]
    return None


class Proxy:
    """The arm's one way out: the seatbelt allows localhost:PORT and nothing else remote. It takes CONNECT
    host:port and a plain-http absolute URI, resolves the host itself and judges every address it resolves to
    at connect time — anything not global (private, loopback, link-local, CGNAT and so the tailnet, multicast,
    reserved) is refused, so a public name pointing at 127.0.0.1 or the LAN is refused too — then connects to
    the address it judged, never resolving again. HOSTS (exact names) pass on 443; any other host, and port 80,
    only with RESEARCH (the brief asked for the web). Each decision is one JSON line in LOG (P2's p2-proxy.py,
    exact names since S0). ON_VENDOR (F7: the arm's Credential.withdraw) runs once, at the first request for one
    of TRIGGER (default HOSTS; SIGNIN_HOSTS where a CLI asks a host it signs nothing to first) on a port the rule
    passes, before the name is resolved and before any answer goes back: the CLI read
    its login to sign that request, and nothing reaches the vendor, so no model's reply and no tool call, until
    the login is off the disk. Its result is a line of LOG ({"withdraw": …}) and self.withdrawal. With ON_VENDOR,
    RESEARCH opens only once that withdrawal has run and held (or the login is kept by design): until then only
    HOSTS pass, as with research off, so a CLI whose vendor request goes to a host HOSTS lacks fails as it would
    without research, never reaching the model with its login still on disk (round 6). stop() closes every tunnel
    and request still open, not only the listening socket: a leftover of the arm keeps no door (round 6)."""

    def __init__(self, hosts, research=False, log=None, on_vendor=None, trigger=None):
        self.hosts = {h.lower().rstrip(".") for h in hosts}
        # a trigger outside HOSTS would withdraw at a request the rule refuses anyway: only HOSTS' own names count
        self.trigger = {h.lower().rstrip(".") for h in trigger} & self.hosts if trigger else set(self.hosts)
        if trigger and not self.trigger:
            raise FenceError("the withdrawal's trigger names none of the vendor's hosts: no login could be withdrawn")
        self.research = bool(research)
        self.log = log
        self.lock = threading.Lock()
        self.server = None
        self.decisions = []
        self.on_vendor = on_vendor
        self.withdrawal = None
        self._vendor_lock = threading.Lock()
        self._open = set()   # the sockets of every request in flight and tunnel open: stop() closes them

    def judge(self, host, port):
        """((family, sockaddr), None) to connect to, or (None, why)."""
        h = (host or "").lower().rstrip(".").strip("[]")
        w = self.withdrawal
        if w is not None and not (w.get("ok") or w.get("kept")):
            # the login is still on disk: no connection at all, the vendor's included, so no model answers and no
            # tool runs with it there (round 6's fourth review: the vendor's was still let through)
            return None, "the login's withdrawal did not hold (F7): every connection refused"
        if h not in self.hosts and not self.research:
            return None, "not the CLI's vendor host and research is off"
        if h not in self.hosts and not self._research_open():
            return None, "not the CLI's vendor host, and research opens only once the login is withdrawn (F7)"
        if port not in PORTS and not (self.research and self._research_open() and port == 80):
            return None, "port %s" % port
        try:
            infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError, ValueError) as e:
            # a label over 63 bytes or an empty one raises UnicodeError: refused and logged, never a dead thread
            return None, "resolve: %s" % e
        if not infos:
            return None, "resolve: no address"
        for fam, _, _, _, sa in infos:
            ip = ipaddress.ip_address(sa[0].split("%")[0])
            if not ip.is_global:
                return None, "%s resolves to %s, not global" % (h, ip)
            inner = embedded_v4(ip)
            if inner is not None and not inner.is_global:
                return None, "%s resolves to %s, which carries %s, not global" % (h, ip, inner)
        return (infos[0][0], infos[0][4]), None

    def _research_open(self):
        w = self.withdrawal
        return self.on_vendor is None or (w is not None and bool(w.get("ok") or w.get("kept")))

    def note(self, **kw):
        kw["t"] = round(time.time(), 3)
        with self.lock:
            if "method" in kw:
                self.decisions.append(kw)
            if self.log:
                with open(self.log, "a") as f:
                    f.write(json.dumps(kw) + "\n")

    def vendor_once(self, host):
        """ON_VENDOR, the first time a connection to HOST, one of TRIGGER, is allowed; every later caller waits for
        that first one to finish, so no connection to a sign-in host opens while the login is still on disk."""
        if not self.on_vendor:
            return
        with self._vendor_lock:
            if self.withdrawal is not None:
                return
            try:
                out = self.on_vendor()
            except Exception as e:   # noqa: BLE001 — a withdrawal that crashed is one that did not happen
                out = {"ok": False, "why": "%s: %s" % (type(e).__name__, e)}
            if not isinstance(out, dict):
                out = {"ok": False, "why": "the withdrawal returned no record"}
            out["host"] = host   # in place: the Credential's own record names the host too
            self.withdrawal = out
            self.note(withdraw=out)

    def start(self):
        proxy = self

        class Handler(socketserver.StreamRequestHandler):
            # unbuffered: the request is read a byte at a time, so nothing past its headers sits in a buffer the
            # pipe never sees (a POST body, a ClientHello sent at once; the fourth landing review, finding 7)
            rbufsize = 0

            def handle(self):
                with proxy.lock:
                    if proxy.server is None:
                        return
                    proxy._open.add(self.connection)
                try:
                    proxy.serve(self)
                finally:
                    up = getattr(self, "up", None)
                    with proxy.lock:
                        proxy._open.discard(self.connection)
                        proxy._open.discard(up)
                    if up is not None:
                        try:
                            up.close()
                        except OSError:
                            pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.server = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self.server.server_address[1]

    @property
    def port(self):
        return self.server.server_address[1] if self.server else None

    def stop(self):
        """The accept loop ended, the listening socket closed, then every connection still open shut both ways: a
        tunnel an arm's leftover (a process out of the group) still holds ends here, not PIPE_IDLE later."""
        if self.server:
            srv, self.server = self.server, None
            srv.shutdown()
            srv.server_close()
        with self.lock:
            left, self._open = list(self._open), set()
        for c in left:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass

    def serve(self, h):
        line = h.rfile.readline(8192).decode("latin-1").strip()
        try:
            method, target, _ = line.split(" ", 2)
        except ValueError:
            return
        headers, size = [], 0
        while True:
            x = h.rfile.readline(8192)
            if x in (b"\r\n", b"\n", b""):
                break
            size += len(x)
            if size > MAX_HEADERS:
                return   # a header block that never ends grows nothing past this (the seventh landing review)
            headers.append(x)
        if self.server is None:
            return   # stopped while the request was read: nothing judged, answered or withdrawn (round 6's third review)
        path = ""
        try:
            if method == "CONNECT":
                host, _, p = target.rpartition(":")
                port = int(p or 443)
            elif target.startswith("http://"):
                hostport, _, path = target[len("http://"):].partition("/")
                host, _, p = hostport.partition(":")
                port = int(p or 80)
            else:
                h.wfile.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                return
        except ValueError:
            h.wfile.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            return
        body = b""
        if method != "CONNECT":
            if (host or "").lower().rstrip(".").strip("[]") in self.trigger and port in PORTS:
                self.vendor_once(host)   # F7 before the name resolves, as below
            addr0, why0 = self.judge(host, port) if host else (None, "no host")
            if addr0 is None:
                # judged before a byte of the body is read: a refused request costs no memory (round 2)
                self.note(method=method, host=host, port=port, ok=False, why=why0)
                h.wfile.write(("HTTP/1.1 403 Forbidden\r\nX-Council-Proxy: %s\r\nContent-Length: 0\r\n\r\n" % why0).encode())
                return
            names = {x.split(b":", 1)[0].strip().lower(): x.split(b":", 1)[1].strip() for x in headers if b":" in x}
            if b"transfer-encoding" in names:
                # a chunked body has no length to stop at: refused rather than read past its end (finding 7)
                h.wfile.write(b"HTTP/1.1 411 Length Required\r\nContent-Length: 0\r\n\r\n")
                return
            try:
                left = int(names.get(b"content-length") or 0)
            except ValueError:
                h.wfile.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                return
            if left < 0 or left > MAX_BODY:
                h.wfile.write(b"HTTP/1.1 413 Payload Too Large\r\nContent-Length: 0\r\n\r\n")
                return
            while left > 0:
                x = h.rfile.read(min(left, 65536))
                if not x:
                    return
                body += x
                left -= len(x)
        if (host or "").lower().rstrip(".").strip("[]") in self.trigger and port in PORTS:
            self.vendor_once(host)
        addr, why = self.judge(host, port) if method == "CONNECT" else (addr0, why0)
        self.note(method=method, host=host, port=port, ok=addr is not None, why=why)
        if addr is None:
            h.wfile.write(("HTTP/1.1 403 Forbidden\r\nX-Council-Proxy: %s\r\nContent-Length: 0\r\n\r\n" % why).encode())
            return
        try:
            up = socket.socket(addr[0], socket.SOCK_STREAM)
            with self.lock:
                if self.server is None:   # stopped meanwhile: no new door
                    up.close()
                    return
                self._open.add(up)
            h.up = up   # the handler's finally drops and closes it
            up.settimeout(15)
            up.connect(addr[1])
            up.settimeout(None)
        except OSError as e:
            self.note(method=method, host=host, port=port, ok=False, why="connect: %s" % e)
            h.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            return
        if method == "CONNECT":
            h.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            h.wfile.flush()
            _pipe(h.connection, up)
            return
        # plain http: this one request, its body by its length, then the answer back and the connection closed. Never
        # a pipe from the arm: a second request on a kept-alive connection would reach this judged address unjudged
        # (finding 7), so the request says `Connection: close` and nothing more of the arm's is read
        up.sendall(("%s /%s HTTP/1.1\r\n" % (method, path)).encode() +
                   b"".join(x for x in headers if not x.lower().startswith(HOP_BY_HOP)) + b"Connection: close\r\n\r\n" +
                   body)
        _relay(up, h.connection)


PIPE_IDLE = 7200   # s a tunnel may sit silent: two hours, past the timeouts council and harness use by default, so a long silent turn is rarely cut; a --timeout above it can be (round 4; round 5 reworded)
MAX_BODY = 16 << 20   # bytes of a plain-http body the proxy holds: past it, 413 (round 2)
HOP_BY_HOP = (b"proxy-", b"connection", b"keep-alive", b"transfer-encoding", b"upgrade", b"te:")


def _relay(src, dst):
    """SRC's bytes to DST until SRC ends: one way, the answer to a plain-http request. Closes both."""
    try:
        while True:
            r, _, _ = select.select([src], [], [], 300)
            if not r:
                return
            data = src.recv(65536)
            if not data:
                return
            dst.sendall(data)
    except (OSError, ValueError):   # ValueError: stop() closed the socket under select (round 6's second review)
        return
    finally:
        src.close()


def _pipe(a, b):
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], PIPE_IDLE)
            if not r:
                return
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
    except (OSError, ValueError):   # ValueError: stop() closed the socket under select (round 6's second review)
        return
    finally:
        b.close()


# ---- F3: the scratch homes ---------------------------------------------------------------------

def _secret_file(path, data):
    """DATA into a new 0600 file at PATH (never through an existing one)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


KEYCHAIN_LOCKED = 36   # /usr/bin/security's exit for errSecInteractionNotAllowed (a locked keychain, no UI to ask)


def _keychain_read(service, account, env=None):
    """The keychain item's secret, read by /usr/bin/security with stdin closed and a timeout (an item whose ACL
    would prompt cannot hang an unattended run), or FenceError."""
    try:
        r = subprocess.run([SECURITY, "find-generic-password", "-s", service, "-a", account, "-w"], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=SECURITY_S, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FenceError("the keychain item %r did not read (%s)" % (service, type(e).__name__))
    if r.returncode == KEYCHAIN_LOCKED:
        # errSecInteractionNotAllowed: the item may well be there, behind a login keychain this session cannot unlock (an
        # ssh shell or a launchd job with no GUI login) or an access list that would ask (council-macs, 2026-11-19, read
        # the old wording as a missing item)
        raise FenceError("the keychain holding %r is locked to this session, or the item's access list asks a "
                         "confirmation this session cannot show (security exit %d: User interaction is not allowed): "
                         "`security show-keychain-info` says which; `security unlock-keychain` in the session that "
                         "starts the run, or a GUI login of this user, opens a locked one" % (service, r.returncode))
    if r.returncode:
        raise FenceError("the keychain item %r is not in this login's keychain (security exit %d)" % (service, r.returncode))
    return r.stdout[:-1] if r.stdout.endswith(b"\n") else r.stdout


# A builder user's own sign-in for agy (the Argon arm's S2, docs/argon-builder-arm-2026-11-03.md, "agy's sign-in on
# a Mac"): a keychain file in its home holding agy's item alone, its password a random one in a 0600 file beside it, as
# a builder has no login session and so no unlocked login keychain. builder-host make fills it once (from the owner's
# item); each run's per-run keychain is filled from it (agy_secret), so no login password is stored anywhere.
BUILDER_KC = os.path.join("Library", "Keychains", "builder-agy.keychain-db")
BUILDER_PW = os.path.join("Library", "Keychains", "builder-agy.pw")


def _security_i(cmd, env, timeout=None):
    """`security -i` with CMD on stdin — a password or a secret never on argv (`ps` shows argv to every account)."""
    try:
        return subprocess.run([SECURITY, "-i"], input=cmd.encode(), capture_output=True, env=env, timeout=timeout or SECURITY_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FenceError("security: %s" % type(e).__name__)


def builder_signin_put(home, secret):
    """Replace agy's sign-in as this user: Linux's native 0600 JSON in a 0700 directory, or the Mac builder
    keychain with a random password in BUILDER_PW (0600). SECRET is bytes; never put in config or argv."""
    if sys.platform.startswith("linux"):
        _agy_signin_valid(secret)
        path = _agy_signin_path(home)
        for d in (os.path.dirname(os.path.dirname(path)), os.path.dirname(path)):
            os.makedirs(d, mode=0o700, exist_ok=True)
            st = os.lstat(d)
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
                raise FenceError("agy sign-in directory is not this user's own directory")
            os.chmod(d, 0o700)
        fd, tmp = tempfile.mkstemp(prefix=".signin-", dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(secret)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return path
    if sys.platform != "darwin":
        raise FenceError("agy sign-in is supported on macOS and Linux only")
    kc, pwf = os.path.join(home, BUILDER_KC), os.path.join(home, BUILDER_PW)
    os.makedirs(os.path.dirname(kc), mode=0o700, exist_ok=True)
    env = {"HOME": home, "PATH": "/usr/bin:/bin"}
    if os.path.lexists(kc):
        _security_i('delete-keychain "%s"\n' % kc, env)
        if os.path.lexists(kc):
            os.unlink(kc)
    pw = os.urandom(24).hex()
    fd = os.open(pwf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(pw + "\n")
    r = _security_i('create-keychain -p %s "%s"\n' % (pw, kc), env)
    if r.returncode or not os.path.exists(kc):
        raise FenceError("the builder keychain was not made (security exit %d)" % r.returncode)
    _security_i('set-keychain-settings "%s"\n' % kc, env)   # no lock on a timeout: a run unlocks it each time anyway
    r = _security_i('add-generic-password -s gemini -a antigravity -T %s -X %s "%s"\n' % (SECURITY, secret.hex(), kc), env)
    if r.returncode:
        raise FenceError("agy's item was not put in the builder keychain (security exit %d)" % r.returncode)
    return kc


def builder_signin_read(home):
    """agy's secret from HOME's native Linux file or Mac builder keychain; FenceError, never a fallback."""
    if sys.platform.startswith("linux"):
        path = _agy_signin_path(home)
        try:
            for d in (os.path.dirname(os.path.dirname(path)), os.path.dirname(path)):
                st = os.lstat(d)
                if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
                    raise FenceError("agy sign-in directory is not this user's own directory")
            if os.stat(os.path.dirname(path)).st_mode & 0o077:
                raise FenceError("agy sign-in directory must be mode 0700 (chmod 700 the antigravity-cli directory)")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as f:
                st = os.fstat(f.fileno())
                if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                        or stat.S_IMODE(st.st_mode) != 0o600):
                    raise FenceError("agy sign-in must be this user's regular 0600 file, with no links")
                data = f.read(65537)
            _agy_signin_valid(data)
            return data
        except OSError as e:
            raise FenceError("agy sign-in file did not read (%s): sign in with agy as this builder user" % type(e).__name__)
    if sys.platform != "darwin":
        raise FenceError("agy sign-in is supported on macOS and Linux only")
    kc, pwf = os.path.join(home, BUILDER_KC), os.path.join(home, BUILDER_PW)
    try:
        with open(pwf) as f:
            pw = f.read().strip()
    except OSError as e:
        raise FenceError("the builder keychain's password did not read (%s)" % type(e).__name__)
    if not re.fullmatch(r"[0-9a-f]{16,128}", pw):
        raise FenceError("the builder keychain's password file is not ours")
    env = {"HOME": home, "PATH": "/usr/bin:/bin"}
    r = _security_i('unlock-keychain -p %s "%s"\n' % (pw, kc), env)
    if r.returncode:
        raise FenceError("the builder keychain did not unlock (security exit %d)" % r.returncode)
    try:
        r = subprocess.run([SECURITY, "find-generic-password", "-s", "gemini", "-a", "antigravity", "-w", kc],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=SECURITY_S, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FenceError("the builder keychain's item did not read (%s)" % type(e).__name__)
    if r.returncode or not r.stdout.strip():
        raise FenceError("agy's item is not in the builder keychain (security exit %d)" % r.returncode)
    return r.stdout[:-1] if r.stdout.endswith(b"\n") else r.stdout


def agy_secret():
    """Linux's native file; on Mac the builder keychain where present, else the login's own item."""
    home = os.path.expanduser("~")
    if sys.platform.startswith("linux") or os.path.lexists(os.path.join(home, BUILDER_KC)):
        return builder_signin_read(home)
    return _keychain_read("gemini", "antigravity")


def claude_source(cfg=None):
    """(config dir, its keychain service, its .claude.json): --claude-config, else the caller's
    CLAUDE_CONFIG_DIR, else the home folder's .claude. Claude Code names a non-default dir's item by the first 8 hex of the
    dir's sha256 (record P3)."""
    named = cfg or os.environ.get("CLAUDE_CONFIG_DIR")
    d = named or os.path.join(os.path.expanduser("~"), ".claude")
    svc = "Claude Code-credentials" + ("-" + hashlib.sha256(named.encode()).hexdigest()[:8] if named else "")
    meta = os.path.join(d, ".claude.json") if named else os.path.join(os.path.expanduser("~"), ".claude.json")
    return d, svc, meta


def _signed_in(data):
    try:
        return isinstance(json.loads(data).get("claudeAiOauth"), dict)
    except (ValueError, AttributeError, UnicodeDecodeError):
        return False


def _expiry(oauth):
    """A sign-in's access-token expiry (epoch ms): None where it names none (no key, or null), read as never expiring
    as main's gate read it; 0, gone already, where it names one no clock reads (a bool, a string, NaN, an infinity, a
    time at or before 1970 or past year 5138), which the gate refuses as main's refused 0, a negative and a bool, and
    the pick ranks last (council-macs' build review: reading those as none passed a dead token and preferred it). One
    reading for _login_rank and _home_claude's gate, so the pick never takes what the gate then refuses."""
    o = oauth or {}
    if o.get("expiresAt") is None:
        return None
    exp = o["expiresAt"]
    if isinstance(exp, bool) or not isinstance(exp, (int, float)):
        return 0
    # the range alone: NaN fails every comparison, and an int past a float's reach compares exactly (math.isfinite
    # raised OverflowError on one); time.localtime reads every value it passes
    return exp if 0 < exp < 1e14 else 0


def _login_rank(data):
    """The order _claude_login picks a sign-in by: one holding an access token before one without, then the later
    expiry, a sign-in naming none ranking as never expiring (as _home_claude's gate reads it)."""
    oauth = json.loads(data).get("claudeAiOauth") or {}
    tok, exp = oauth.get("accessToken"), _expiry(oauth)
    return (isinstance(tok, str) and bool(tok), float("inf") if exp is None else exp)


def _claude_login(src, svc):
    """(credential, where it was read, what else was tried, every sign-in read — for a scan of both stores): the
    login's keychain item, where Claude Code keeps it on
    macOS, and the dir's .credentials.json — of those holding a sign-in (`claudeAiOauth`), the one with an access token
    that expires last (_login_rank), the keychain on a tie. Claude Code writes the file where it cannot write the
    keychain (a sign-in over ssh, its keychain locked), so the item can hold an older, expired token beside a fresh
    file (presumably; council-macs, 2026-11-19: a Mac's arm refused a token that had expired at 00:18 that morning;
    which store held it was not read, hence the source returned). A file holding only an MCP server's OAuth signs nothing in (a
    config dir on 2026-10-30), so it is passed over, never copied as the login."""
    tried, found = [], []
    try:
        data = _keychain_read(svc, _user())
        if _signed_in(data):
            found.append((data, "the keychain item %r" % svc))
        else:
            tried.append("the keychain item %r holds no sign-in" % svc)
    except FenceError as e:
        tried.append(str(e))
    f = os.path.join(src, ".credentials.json")
    try:
        with open(f, "rb") as x:
            data = x.read()
        if _signed_in(data):
            found.append((data, f))
        else:
            tried.append("%s holds no sign-in" % f)
    except OSError:
        tried.append("no %s" % f)
    if found:
        data, where = max(found, key=lambda c: _login_rank(c[0]))   # max keeps the first of a tie: the keychain's
        lost, top = [], _login_rank(data)
        for d, w in found:
            if w != where:
                # named by what decided the pick: no token, a tie (the keychain kept), else an earlier expiry
                rank = _login_rank(d)
                if not rank[0]:
                    why = "with no access token"
                elif not rank[1]:   # before the tie: two that name none a clock reads are no "same time"
                    why = "naming an expiry no clock reads"
                elif rank == top:
                    why = "expiring at the same time, the keychain kept"
                else:
                    why = "expiring earlier, at %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(rank[1] / 1000.0))
                lost.append("%s (a sign-in %s)" % (w, why))
        return data, where, lost + tried, [d for d, w in found]
    raise FenceError("no Claude login to copy: %s" % "; ".join(tried))


# Claude Code's own variables for a login handed on a file descriptor (its binary, 2.1.314): the CLI drains the pipe
# once and no file holds the login. A .credentials.json in the box is read again after the first connection: withdrawn
# there, claude said "Not logged in" (record Q1a), so the Claude arm's login is never in its box at all.
CLAUDE_FD = dict([("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"),
                  ("ANTHROPIC_API_KEY", "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR")])
CLAUDE_EXPIRY_MARGIN = 120   # s past the run's end an access token must still hold


def _when(t, until):
    """T (epoch s) as an hour, with its date where T is past or its day is not both today's and the run's end's: an
    hour alone read as tonight's for a token gone that morning (council-macs)."""
    day = time.localtime(t)[:3]
    plain = t >= time.time() and day == time.localtime()[:3] and day == time.localtime(until)[:3]
    return time.strftime("%H:%M" if plain else "%Y-%m-%d %H:%M", time.localtime(t))


def _home_claude(box, cfg=None, token_env=None, until=None):
    """The box's scratch config dir: a .claude.json holding oauthAccount alone (H4) and no login. The login goes on a
    pipe (Credential.pipe, CLAUDE_FD): the access token of the login's credential (of its keychain item and the dir's
    .credentials.json, the one that expires last: _claude_login; P3), or with TOKEN_ENV (the caller's own CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY, no
    --claude-config) that token — never a refresh token, never a file or a variable the arm's shell could read
    (F7). On a `claude setup-token` login's home (a token row's), with no TOKEN_ENV, its `.oauth-token` is that token
    (the core's token_login_env). An access token that expires before UNTIL (the run's end, epoch seconds) refuses the arm: it holds no
    refresh token and its proxy no refresh host, so it would fail mid-run."""
    d = os.path.join(box, "home", ".claude")
    os.makedirs(d, mode=0o700)
    src, svc, meta = claude_source(cfg)
    if not token_env:
        # a `claude setup-token` login's home holds no sign-in to copy: its token is the home's `.oauth-token`, which no
        # run hands its children (the core's token_login_env, the one rule; token-children)
        token_env = _common().token_login_env({"CLAUDE_CONFIG_DIR": src}) or None
    if token_env:
        var = "ANTHROPIC_API_KEY" if token_env.get("ANTHROPIC_API_KEY") else "CLAUDE_CODE_OAUTH_TOKEN"
        tok, values = token_env.get(var) or "", secret_strings(*token_env.values())
    else:
        data, where, others, every = _claude_login(src, svc)
        oauth = json.loads(data).get("claudeAiOauth") or {}
        var = "CLAUDE_CODE_OAUTH_TOKEN"
        # both stores' tokens looked for in what the arm leaves (F7), the one handed on or not
        tok, values = oauth.get("accessToken") or "", secret_strings(*every)
        exp = _expiry(oauth)
        if until and exp is not None and exp / 1000.0 < until + CLAUDE_EXPIRY_MARGIN:
            # a short store label, the expiry, then the rest: council's receipt keeps a refusal's first 120 characters
            # (receipt_lines), and the full store name (a keychain item's, a file's path) first pushed the time past
            # them (landing review, 2026-11-21); the full name follows as `read from`
            label = "the keychain" if where.startswith("the keychain") else "its .credentials.json"
            raise FenceError("the Claude login's access token in %s %s, before the run can end (%s): the arm holds no "
                             "refresh token and its proxy no refresh host; a session on that login refreshes it; read "
                             "from %s%s" % (label, "expires at %s" % _when(exp / 1000.0, until) if exp else
                                            "names an expiry no clock reads, so it may be gone", _when(until, until),
                                            where, "; also tried: " + "; ".join(others) if others else ""))
    if not isinstance(tok, str) or not tok:
        raise FenceError("the Claude login holds no access token to hand the arm")
    cred = Credential("claude", secrets=values, pipe=(CLAUDE_FD[var], tok.encode("utf-8")))
    try:
        with open(meta) as x:
            acct = json.load(x).get("oauthAccount")
    except (OSError, ValueError, AttributeError):
        acct = None
    with open(os.path.join(d, ".claude.json"), "w") as x:
        json.dump({"oauthAccount": acct} if acct else {}, x)
    env = {"CLAUDE_CONFIG_DIR": d}
    # what a Claude started again by the arm's shell would read as its own config
    ro = [os.path.join(d, n) for n in ("settings.json", "settings.local.json", "CLAUDE.md", ".mcp.json")]
    return env, ro, cred


def _home_codex(box, source_home=None):
    """The box's scratch CODEX_HOME holding the login's auth.json alone, 0600 (record B, P3: the owner's file is not rewritten)."""
    d = os.path.join(box, "home", ".codex")
    os.makedirs(d, mode=0o700)
    src = str(login_road.signin_path("codex", source_home or login_road.native_home("codex")))
    try:
        with open(src, "rb") as x:
            data = x.read()
        _secret_file(os.path.join(d, "auth.json"), data)
    except OSError as e:
        raise FenceError("Codex's %s does not read (%s): no sign-in to copy" % (src, e.strerror or e))
    cred = Credential("codex", files=[os.path.join(d, "auth.json")], secrets=secret_strings(data))
    return {"CODEX_HOME": d}, codex_ro(d), cred


# read-only to the Codex arm, in its scratch CODEX_HOME: the configs codex would load, and auth.json, which F7
# withdraws at the first vendor request (from outside the box) and which a token refresh would otherwise write back
# where the arm's shell reads it (as agy 1.4.12 did with its token file, S4). harness's research mode builds the
# Codex arm's profile, so it names the same list (S5's landing review: it named none)
CODEX_RO = ("config.toml", "AGENTS.md", "hooks.json", "auth.json")


def codex_ro(codex_home):
    return [os.path.join(codex_home, n) for n in CODEX_RO]


def hook_python():
    """The interpreter agy runs our hook with: this one where the profile reads it, else /usr/bin/python3."""
    real = os.path.realpath(sys.executable)
    return real if any(real.startswith(p + "/") for p in OS_READS) else "/usr/bin/python3"


AGY_SIGNIN_FILE = "antigravity-oauth-token"   # beside agy's state, .gemini/antigravity-cli under HOME: 1.4.12's (S4)
AGY_SIGNIN_MAX = 64 * 1024


def agy_cli_dir():
    """agy's state folder as agy and account read it: $GEMINI_CLI_HOME, else .gemini under HOME (round 6: the tenancy
    was judged on one home and the state copied from another)."""
    # Linux agy ignores GEMINI_CLI_HOME: only HOME moves it (1.5.2's probe; agy-linux)
    return str(login_road.native_home("antigravity", platform=sys.platform) / "antigravity-cli")


def builder_signin_file(cli=None):
    """A builder's own agy sign-in (docs/agy-builder-signin-2026-11-08/): the file agy 1.5.3 writes when it is signed in
    over ssh, in CLI (agy_cli_dir()), when it is there and the caller is a builder host's user (named for its vendor, or
    holding a builder keychain). The owner's own council arm never takes this road: its login item stays its sign-in.
    Returns the path, or None."""
    home = os.path.expanduser("~")
    # the agy builder alone by name: `claude` and `codex` are builders of other CLIs (council-arm-users' round 2: a runner
    # login named `claude` would otherwise take this road)
    if _user() != AGY_BUILDER and not os.path.lexists(os.path.join(home, BUILDER_KC)):
        return None
    p = os.path.join(cli or agy_cli_dir(), AGY_SIGNIN_FILE)
    return p if os.path.lexists(p) else None


def _read_signin_file(p):
    """The sign-in file's bytes: a plain file of the caller's own, never a link, at most AGY_SIGNIN_MAX bytes, holding a
    JSON object; else FenceError (a builder whose file is there but unreadable never falls back to a stale keychain
    copy unsaid)."""
    try:
        # O_NONBLOCK: a FIFO there never blocks the run (fstat then refuses it, as any non-plain file)
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | os.O_NONBLOCK)
    except OSError as e:
        raise FenceError("the builder's agy sign-in %s does not open (%s)" % (p, e.strerror or type(e).__name__))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
            raise FenceError("the builder's agy sign-in %s is not a plain file of this user's" % p)
        if st.st_size > AGY_SIGNIN_MAX:
            raise FenceError("the builder's agy sign-in %s is larger than any sign-in (%d bytes)" % (p, st.st_size))
        data = os.read(fd, AGY_SIGNIN_MAX + 1)
    finally:
        os.close(fd)
    if len(data) > AGY_SIGNIN_MAX:   # grown since the fstat: refused as it would be by its size
        raise FenceError("the builder's agy sign-in %s is larger than any sign-in" % p)
    try:
        ok = isinstance(json.loads(data.decode("utf-8")), dict)
    except (ValueError, UnicodeDecodeError, RecursionError):   # RecursionError: JSON nested past the parser's depth
        ok = False
    if not ok:
        raise FenceError("the builder's agy sign-in %s does not read as agy's (no JSON object)" % p)
    return data


def agy_signin(cli=None):
    """("file", bytes) for a builder's own sign-in file, else ("keychain", bytes) as agy_secret() reads it."""
    p = builder_signin_file(cli)
    if p:
        return "file", _read_signin_file(p)
    return "keychain", agy_secret()


def _agy_signin_path(home):
    # Linux agy ignores GEMINI_CLI_HOME: only HOME moves this file (1.5.2's probe).
    return str(login_road.signin_path("antigravity", login_road.native_home("antigravity", home, {}, "linux")))


def _agy_signin_valid(data):
    try:
        got = json.loads(data) if len(data) <= 65536 else None
        if (isinstance(got, dict) and isinstance(got.get("id_token_email"), str) and got["id_token_email"]
                and isinstance(got.get("auth_method"), str) and got["auth_method"]
                and isinstance(got.get("token"), (str, dict)) and got["token"]):
            return
    except (ValueError, UnicodeError, RecursionError):   # a deep nest is no sign-in, never a traceback
        pass
    raise FenceError("agy sign-in file holds no supported sign-in (auth_method, id_token_email, token)")


def _home_agy(box, research=False, source_home=None, read_only=False):
    """box/home as agy's HOME (H5, P3): its three small state files, an empty mcp_config.json, our hook as the
    only one (box/hook, read-only to the arm), and a per-run login keychain holding agy's item alone (empty where a
    builder's own sign-in file is copied in its place, 0600: agy_signin) — made
    under the scratch HOME, whose search list follows HOME, so the owner's list is untouched; never a link to the
    login's own Keychains folder, through which a shell read Claude's credential and the gh token (P3's control)."""
    h = os.path.join(box, "home")
    cli, cfg = os.path.join(h, ".gemini", "antigravity-cli"), os.path.join(h, ".gemini", "config")
    dirs = [cli, cfg, os.path.join(box, "hook")]
    if sys.platform == "darwin":
        dirs.append(os.path.join(h, "Library", "Keychains"))
    for d in dirs:
        os.makedirs(d, mode=0o700, exist_ok=True)
    # the owner's agy home as agy and account read it ($GEMINI_CLI_HOME, else .gemini under HOME; round 6: the tenancy was
    # judged on one home and the state copied from another)
    if (source_home and os.path.realpath(source_home) == os.path.realpath(login_road.native_home("antigravity", platform=sys.platform))
            and not os.path.lexists(login_road.signin_path("antigravity", source_home))):
        source_home = None  # a legacy native-home login may still have its own keychain item alone
    src = os.path.join(source_home, "antigravity-cli") if source_home else agy_cli_dir()
    picked_secret = None
    if source_home:
        _, _, why = login_road.inspect("antigravity", source_home)
        if why:
            raise FenceError("picked agy row: " + why)
        picked_secret = _read_signin_file(str(login_road.signin_path("antigravity", source_home)))
        _agy_signin_valid(picked_secret)
    try:
        with open(os.path.join(src, "settings.json")) as x:
            s = json.load(x)
        s = {k: s[k] for k in ("colorScheme",) if isinstance(s, dict) and k in s}
    except (OSError, ValueError):
        s = {}
    with open(os.path.join(cli, "settings.json"), "w") as x:
        json.dump(s, x)
    for n in ("installation_id", "jetski_state.pbtxt"):
        if os.path.isfile(os.path.join(src, n)):
            shutil.copyfile(os.path.join(src, n), os.path.join(cli, n))
    open(os.path.join(cfg, "mcp_config.json"), "w").close()
    hook = os.path.join(box, "hook", "agy_hook.py")
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "agy_hook.py"), hook)
    os.chmod(hook, 0o444)
    with open(os.path.join(cfg, "hooks.json"), "w") as x:
        flags = (" --research" if research else "") + (" --read-only" if read_only else "")
        json.dump({"council": {"PreToolUse": [{"matcher": "*", "hooks": [
            {"type": "command", "command": "%s -I %s%s" % (shlex.quote(hook_python()), shlex.quote(hook), flags),
             "timeout": 10}]}]}}, x)
    if sys.platform.startswith("linux"):
        secret = (picked_secret if picked_secret is not None else agy_secret())
        token = os.path.join(cli, AGY_SIGNIN_FILE)
        _secret_file(token, secret)
        ro = [os.path.join(cfg, "hooks.json"), os.path.join(cfg, "mcp_config.json"), os.path.join(cli, "settings.json"),
              token, os.path.join(box, "hook") + "/"]
        additions = login_road.environment("antigravity", os.path.join(h, ".gemini"), {}, platform=sys.platform)
        return additions, ro, Credential("agy", files=[token], secrets=secret_strings(secret))
    # macOS alone uses securityd and a per-run login keychain. Council seatbelts remain Mac-only;
    # Linux vendor builds use agy's native sandbox, not this module's Seatbelt profile/probe.
    # A builder's own sign-in file, else a builder keychain's item, else the login's item. agy 1.5.3 keeps its token in
    # a "composite" store: the keyring first, the file only when the keyring holds no item or errors ("Failed to load
    # stored token from keyring, falling back to file"), and the same whether or not it runs under ssh (probes P1-P3 on
    # the Linux build; darwin's is the same Go package, its keychain backend aside: the owner's root probe checks it;
    # docs/agy-builder-signin-2026-11-08/). So on the file road the per-run keychain is made empty: an item there, the
    # copied keychain one, would shadow the builder's own file (the laptop's builder, 2026-11-08: a sign-in page).
    kind, secret = ("file", picked_secret) if picked_secret is not None else agy_signin(src)
    kc = os.path.join(h, "Library", "Keychains", "login.keychain-db")
    kenv = {"HOME": h, "PATH": "/usr/bin:/bin"}
    try:
        r = subprocess.run([SECURITY, "create-keychain", "-p", "council", kc], capture_output=True, env=kenv,
                           stdin=subprocess.DEVNULL, timeout=SECURITY_S)
        if r.returncode:
            raise FenceError("the per-run keychain was not made (security exit %d)" % r.returncode)
        subprocess.run([SECURITY, "set-keychain-settings", kc], capture_output=True, env=kenv,
                       stdin=subprocess.DEVNULL, timeout=SECURITY_S)
        if kind == "keychain":
            # the secret on stdin as hex, never on argv (`ps` shows argv to every account)
            cmd = 'add-generic-password -s gemini -a antigravity -T %s -X %s "%s"\n' % (SECURITY, secret.hex(), kc)
            r = subprocess.run([SECURITY, "-i"], input=cmd.encode(), capture_output=True, env=kenv, timeout=SECURITY_S)
            if r.returncode:
                raise FenceError("agy's item was not copied into the per-run keychain (security exit %d)" % r.returncode)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise FenceError("the per-run keychain: %s" % type(e).__name__)
    # agy 1.4.12 writes its sign-in back as a file beside its state once it has refreshed it (S4's live run: F7's end
    # scan found the login's strings there, the paper withheld), where the arm's shell could read it and start agy
    # again. The arm may not write it (the kernel refuses), and F7 withdraws and looks for it like any login file —
    # the builder's own copy on the file road too: agy reads it in the same load as a keychain item, so at the same
    # point F7's trigger already waits for.
    token = os.path.join(cli, AGY_SIGNIN_FILE)
    if kind == "file":
        _secret_file(token, secret)   # 0600, never over a planted one (O_EXCL)
    ro = [os.path.join(cfg, "hooks.json"), os.path.join(cfg, "mcp_config.json"), os.path.join(cli, "settings.json"),
          token, os.path.join(box, "hook") + "/"]
    return {"HOME": h}, ro, Credential("agy", files=[token], keychain=kc, secrets=secret_strings(secret))


def arm_home(cli, box, cfg=None, token_env=None, until=None, research=False, source_home=None, read_only=False):
    """The scratch home for CLI ("claude", "codex", "agy") in BOX: (env additions, paths the profile keeps
    read-only to the arm, its Credential for F7), or FenceError. UNTIL: the run's end, which Claude's access token
    must outlive. The caller removes it with drop_box()."""
    box = os.path.realpath(box)
    os.makedirs(os.path.join(box, "tmp"), mode=0o700, exist_ok=True)
    if cli == "claude":
        out = _home_claude(box, cfg, token_env, until)
    elif cli == "codex":
        out = _home_codex(box, source_home)
    elif cli == "agy":
        out = _home_agy(box, research, source_home, read_only=read_only)   # RESEARCH: agy_hook.WEB; READ_ONLY: denies agy_hook.WRITES
    else:
        raise FenceError("no scratch home for %r" % cli)
    cred = out[2]
    if cred is not None and not cred.keep and not cred.needles():
        # a login shape secret_strings finds nothing in (a CLI update renamed its keys) would leave F7's scans
        # passing without looking: refused, never blind (the sixth landing review's S3, decided by the seventh)
        raise FenceError("the %s login holds nothing F7 can look for (no key named token, secret, key or password): "
                         "no arm runs whose withdrawal cannot be checked" % cli)
    return out


def _common():
    """The core's common, beside this file (its callers loaded it already; a test may not have)."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    import common
    return common


def box_why(cwd):
    """Why CWD is not the copy (or the review's repo) in a council arm's box, or None: the one rule harness's research
    mode keeps over its --cwd (the isolation design's S3). The seatbelt opens the box and nothing else of the user's
    (F4), so what an arm reads is the box; what is left to ask is whether the box is a council's — named `box`, CWD
    its `copy` or `repo`, two folders (the review's) or three (an arm's) under a run dir that holds the council's
    marker, is this account's and is closed to others (0700). The rules this replaced read what F4 now holds: a copy
    under ~ or in the home repo, a dot in its path (the old Codex profile's keys), a `.git` with a remote or
    alternates (S2's copy has none; the review's repo is git_copy's, and a shell in it reaches no other repo's objects
    and no login to fetch with). The marker is a statement, not a proof: a caller who builds such a folder by hand is
    trusted, as every caller of research mode is."""
    real = os.path.realpath(cwd)
    box = os.path.dirname(real)
    if os.path.basename(real) not in ("copy", "repo") or os.path.basename(box) != "box":
        return ("--cwd %s is no council arm's copy (<run>/<phase>/<arm>/box/copy, or <run>/review/box/repo): research "
                "mode reads what wharf's council made" % real)
    marker = _common().COUNCIL_MARKER
    up = lambda p, n: up(os.path.dirname(p), n - 1) if n else p
    def marked(d):
        # a regular file of this account's, never a link: keel's sheep_gate judges a run dir the same way (round 6)
        try:
            st = os.lstat(os.path.join(d, marker))
        except OSError:
            return False
        return stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
    run = next((d for d in (up(box, 2), up(box, 3)) if marked(d)), None)
    if not run:
        return "--cwd %s: no run dir holding %s two or three folders above its box" % (real, marker)
    st = os.stat(run)
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        return "the run dir %s is not this account's alone (0700): no copy is read from it" % run
    return None


def probe_wall_why(req):
    """A wall override belongs to the live monthly run that made this exact arm, source and prompt.
    Like box_why's marker, the runner's record is a statement by a trusted caller; an arm cannot write it."""
    wall = req.get("probe-wall")
    if not wall:
        return None
    refused = "--probe-wall is only for a verified monthly fences candidate"
    if wall not in ("vendor", "seatbelt"):
        return refused + "; its wall is vendor or seatbelt"
    try:
        cwd = os.path.realpath(req["cwd"])
        why = box_why(cwd)
        if why:
            return refused + ": " + why
        arm = os.path.dirname(os.path.dirname(cwd))
        phase, run = os.path.dirname(arm), os.path.dirname(os.path.dirname(arm))
        if (os.path.basename(phase) != "arms" or req.get("review") or not req.get("web")
                or req.get("name") != "council-arms-" + os.path.basename(arm)
                or os.path.realpath(req["prompt_file"]) != os.path.join(arm, "prompt.md")):
            return refused
        record = os.path.join(run, "run.json")
        st = os.lstat(record)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
            return refused
        with open(record) as stream:
            state = json.load(stream)
        if (not isinstance(state, dict) or state.get("kind") != "fences" or state.get("wall") != wall
                or state.get("ended") is not None or state.get("research") is not True
                or not re.fullmatch(r"[0-9a-f]{32}", str(state.get("id", "")))
                or req.get("council") != state["id"] + ":arms"
                or os.path.realpath(req["repo"]) != os.path.realpath(state["home"])):
            return refused
    except (OSError, ValueError, KeyError, TypeError) as e:
        return refused + " (the run record does not read: %s)" % type(e).__name__
    return None


def in_box(box, path):
    """True when PATH lies inside BOX with no link on the way: no folder between them, nor PATH itself, is a link,
    and its real path is under BOX's. A path an arm could have redirected is never one the owner's process acts on
    (round 2: a link planted at the scratch home's Library/Keychains would have had `security delete-keychain` delete the
    owner's login keychain)."""
    rb = os.path.realpath(box)
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(box))
    if rel.startswith(".."):
        return False
    q = os.path.abspath(box)
    for part in rel.split(os.sep):
        q = os.path.join(q, part)
        if os.path.islink(q):
            return False
    return os.path.realpath(path).startswith(rb + os.sep)


def drop_box(box, user=None, shared=False):
    """The per-run keychain out of securityd's list (its search list is the scratch HOME's), then BOX removed:
    the copy, the scratch home and its credential, and, on the user's road, the CLI staged beside it (unstage_install).
    USER: the arm's own macOS user, who removes the keychain and the box first, the runner only what is left. SHARED,
    for a caller whose boxes share_box may have shared (council's), with no USER: the user recorded beside the box
    (share_box's `box-user`, written before it shares anything), never today's config nor the run's record, so a box
    never shared takes the runner's road and a leftover of a crashed run the user's. A `box-user` there that does not
    read leaves the box as it is: whose it is is not known, and the runner's road in a box the user may have
    rearranged is the hazard the user's road is for (the landing review's S1). Neither: the runner's road, and nothing
    beside the box is read or removed, as a box in a folder others write (agybuild's, straight in TMPDIR) may have a
    `box-user` or a staged install planted beside it (the second landing review). Never raises."""
    try:
        _drop_box(box, user, shared)
    except Exception as e:
        print("fence: the box %s was not dropped whole (%s): what is left stays for the owner" % (box, type(e).__name__),
              file=sys.stderr)


def _drop_box(box, user, shared=False):
    if user is None and not shared:
        user = None
    else:
        unstage_install(os.path.dirname(os.path.abspath(box)))
        if user is None:
            user = box_user(box)
        unstage_render(os.path.dirname(os.path.abspath(box)), user=None if user is BOX_USER_BAD else user)
    if user is BOX_USER_BAD:
        print("fence: the box %s has a %s beside it that does not read: left as it is, no keychain call" % (box, BOX_USER),
              file=sys.stderr)
        return
    if os.path.isdir(box) and not os.path.islink(box):
        # first out of the profile's write rule: a renamed box is no path an arm's process may write, so nothing it
        # left running can swap a folder for a link between the check below and `security` (round 3: in_box alone
        # lost that race 13 times in 30)
        closed = "%s.closed-%d-%s" % (box, os.getpid(), os.urandom(4).hex())
        try:
            os.rename(box, closed)
            box = closed
        except OSError as e:
            # not closed (an arm can set uchg on its box): never `security` on a path its leftovers may still flip
            # (round 4). The per-run keychain was withdrawn at the first vendor connection; a box whose CLI never got
            # that far ran no tool, so nothing of it lingers to race. The box stays for the owner to remove
            print("fence: the box %s could not be closed (%s): left as it is, no keychain call" % (box, e), file=sys.stderr)
            return
    kc = os.path.join(box, "home", "Library", "Keychains", "login.keychain-db")
    if user:
        # the arm's own user's box: its folders are its to rename even out of the profile's rule (an ACL is no path
        # rule), so nothing runs there as the runner before that user has removed what it may: the keychain call
        # and rm as the user, which a link it planted leads only where it may write; then the runner's rmtree,
        # which follows no link, for the rest (the build review's round 1)
        kenv = {"HOME": os.path.join(box, "home"), "PATH": "/usr/bin:/bin"}
        for argv in ([sudo_as(user, [SECURITY, "delete-keychain", kc], kenv)] if os.path.lexists(kc) else []) + \
                [sudo_as(user, ["/bin/rm", "-rf", box])]:
            try:
                subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL, timeout=max(SECURITY_S, 120), cwd="/")
            except (OSError, subprocess.TimeoutExpired):
                pass
        if os.path.isdir(box) and not os.path.islink(box):
            shutil.rmtree(box, ignore_errors=True)
        return
    if sys.platform == "darwin" and os.path.exists(kc) and in_box(box, kc):
        try:
            subprocess.run([SECURITY, "delete-keychain", kc], capture_output=True, stdin=subprocess.DEVNULL, timeout=SECURITY_S,
                           env={"HOME": os.path.join(box, "home"), "PATH": "/usr/bin:/bin"})
        except (OSError, subprocess.TimeoutExpired):
            pass
    if os.path.isdir(box) and not os.path.islink(box):
        for d, dirs, _ in os.walk(box):
            for x in dirs:
                q = os.path.join(d, x)
                if os.path.islink(q):
                    # os.walk lists a link to a folder among the folders, and chmod follows it: the arm's link would
                    # have the owner's process open a folder outside the box (the fourth landing review, finding 3)
                    continue
                try:
                    os.chmod(q, 0o700, follow_symlinks=False)
                except (OSError, NotImplementedError):
                    pass
        shutil.rmtree(box, ignore_errors=True)


# ---- F7: the login withdrawn -------------------------------------------------------------------
# An arm's shell runs as the owner, inside its box: whatever its login leaves on disk there, the shell can read,
# and with it start its CLI again with the connectors on (P4: Codex's travel over chatgpt.com, the inference host,
# so no network rule tells them apart). So the login leaves the disk once the CLI has read it: at its first request
# to the vendor through the proxy, before any answer comes back, so before the model's first tool call. Claude's
# never enters the box: it goes on a pipe (CLAUDE_FD). What a CLI holds in memory stays out of the shell's reach:
# the three binaries carry the hardened runtime and no get-task-allow, and an attach from inside the arm was
# refused (P6, P7; record Q1, Q4) — the OS's rule, not ours (the doc's "Limits named").

SECRET_KEY = re.compile(r"token|secret|key|password", re.I)
# a value that is an address is no secret, whatever its key (agy's id_token_email, which its own log prints: Q3)
NOT_SECRET = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
MIN_SECRET = 16           # characters: anything shorter is no needle (it would hit at random)
WINDOW = 24               # a long secret is also looked for by three windows of it, so a cut copy is found too
# what F7 writes in place of a login's strings in a file the arm left (round 5's second review: a CLI's log and the
# harness record kept a withdrawn, unrevoked token in plaintext after the paper was withheld)
F7_MARK = b"[login withdrawn: F7]"
CODEX_TOOL_ITEMS = ("command_execution", "file_change", "web_search", "mcp_tool_call")


def secret_strings(*blobs):
    """The values a credential holds, to look for and never to show: from JSON (or base64 of JSON, a keyring's
    form), every string under a key naming a token, a secret, a key or a password — an account id, an expiry, a
    scope list or an email address is no secret; else the whole blob. Each MIN_SECRET characters or more."""
    import base64
    out = []

    def walk(x, key=""):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, str(k))
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and SECRET_KEY.search(key) and len(x) >= MIN_SECRET and not NOT_SECRET.fullmatch(x):
            out.append(x)
    for blob in blobs:
        text = (blob.decode("utf-8", "replace") if isinstance(blob, bytes) else str(blob or "")).strip()
        parsed = False
        for cand in (text, text.split(":", 1)[-1]):
            for form in (cand, None):
                try:
                    j = json.loads(form if form is not None else base64.b64decode(cand, validate=True).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(j, (dict, list)):
                    parsed = True
                    walk(j)
        if not parsed and len(text) >= MIN_SECRET:
            out.append(text)
    return list(dict.fromkeys(out))


class Credential:
    """F7: one arm's login. FILES: its files in the box (Codex's auth.json); KEYCHAIN: the per-run keychain under the
    scratch HOME (agy's), deleted whole; PIPE: (the CLI's variable, the bytes) for a login handed on a file
    descriptor and never written (Claude's: open_pipe()); SECRETS: the values, held in memory for the scan and
    never written, logged or printed — a scan says which files, never what matched. KEEP: why the arm keeps its
    login for the whole run (a CLI that needs it again: the doc's "Limits named"), else None. withdraw() is the
    proxy's ON_VENDOR."""

    def __init__(self, cli, files=(), keychain=None, secrets=(), keep=None, pipe=None, user=None):
        self.cli, self.files, self.keychain, self.secrets, self.keep = cli, list(files), keychain, list(secrets), keep
        self.pipe = pipe
        self.user = user   # the arm's own macOS user (arm_user): withdraw() removes the login as that user
        self.withdrawn = None
        self.unread = []   # the last scan's files that did not read even as the arm's user (scan)

    def open_pipe(self):
        """(the CLI's variable, a read fd): a new pipe holding the login, its write end closed, inheritable. The caller
        sets the variable to the fd's number, passes the fd to the CLI (pass_fds) and closes it once the CLI ran."""
        var, data = self.pipe
        r, w = os.pipe()
        try:
            os.write(w, data)
        finally:
            os.close(w)
        os.set_inheritable(r, True)
        return var, r

    @classmethod
    def in_box(cls, cli, box):
        """The login's places in BOX alone, no secrets: for a caller that only withdraws (harness, for Codex)."""
        h = os.path.join(os.path.realpath(box), "home")
        if cli == "codex":
            return cls(cli, files=[os.path.join(h, ".codex", "auth.json")])
        if cli == "claude":
            return cls(cli)
        return cls(cli, files=[os.path.join(h, ".gemini", "antigravity-cli", AGY_SIGNIN_FILE)],
                   keychain=os.path.join(h, "Library", "Keychains", "login.keychain-db") if sys.platform == "darwin" else None)

    def present(self):
        """What of the login is still on disk, by name: its files that exist, the per-run keychain's file."""
        left = [os.path.basename(f) for f in self.files if os.path.lexists(f)]
        if self.keychain and os.path.lexists(self.keychain):
            left.append("the per-run keychain")
        return left

    def withdraw(self):
        """Every file unlinked and the per-run keychain deleted (`security delete-keychain` under its scratch HOME,
        the file unlinked after it should that fail), then read back: ok only when nothing is left. A kept login
        is not touched. Never raises. With USER (the arm's own), both run as that user: its folders in the box are
        its to rename, so a link it planted there would lead the runner's unlink to the runner's own files; as the
        user it leads only where that user may write (the build review's round 1, reproduced)."""
        if self.keep:
            self.withdrawn = {"ok": False, "kept": self.keep, "t": round(time.time(), 3)}
            return self.withdrawn
        errs = []
        if self.user:
            errs = self._withdraw_as_user()
            left = self.present()
            self.withdrawn = {"ok": not left and not errs, "left": left, "why": "; ".join(errs) or None,
                              "t": round(time.time(), 3)}
            return self.withdrawn
        for f in self.files:
            try:
                os.unlink(f)
            except FileNotFoundError:
                pass
            except OSError as e:
                errs.append("%s: %s" % (os.path.basename(f), e.strerror or e))
        home = os.path.dirname(os.path.dirname(os.path.dirname(self.keychain))) if self.keychain else None
        if self.keychain and os.path.lexists(self.keychain) and in_box(os.path.dirname(home), self.keychain):
            try:
                subprocess.run([SECURITY, "delete-keychain", self.keychain], capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=SECURITY_S, env={"HOME": home, "PATH": "/usr/bin:/bin"})
            except (OSError, subprocess.TimeoutExpired) as e:
                errs.append("delete-keychain: %s" % type(e).__name__)
            try:
                os.unlink(self.keychain)
            except FileNotFoundError:
                pass
            except OSError as e:
                errs.append("the per-run keychain: %s" % (e.strerror or e))
        left = self.present()
        self.withdrawn = {"ok": not left and not errs, "left": left, "why": "; ".join(errs) or None,
                          "t": round(time.time(), 3)}
        return self.withdrawn

    def _withdraw_as_user(self):
        errs = []
        try:
            home = os.path.dirname(os.path.dirname(os.path.dirname(self.keychain))) if self.keychain else None
            argv = []
            if self.keychain and os.path.lexists(self.keychain) and in_box(os.path.dirname(home), self.keychain):
                argv.append(sudo_as(self.user, [SECURITY, "delete-keychain", self.keychain],
                                    {"HOME": home, "PATH": "/usr/bin:/bin"}))
            gone = [f for f in self.files + [self.keychain] if f]
            if gone:
                argv.append(sudo_as(self.user, ["/bin/rm", "-f", "--"] + gone))
        except Exception as e:
            # sudo_as reads the core (unattended_caller): a failure there is a withdrawal that did not run, never a raise
            return ["as %s: %s" % (self.user, type(e).__name__)]
        for a in argv:
            try:
                r = subprocess.run(a, capture_output=True, stdin=subprocess.DEVNULL, timeout=max(SECURITY_S, 20), cwd="/")
                if r.returncode and "/bin/rm" in a:
                    errs.append("rm as %s: exit %d" % (self.user, r.returncode))
            except (OSError, subprocess.TimeoutExpired) as e:
                errs.append("as %s: %s" % (self.user, type(e).__name__))
        return errs

    def needles(self):
        out = []
        for s in self.secrets:
            b = s.encode("utf-8")
            out.append(b)
            if len(b) > 2 * WINDOW:
                out += [b[-WINDOW:], b[len(b) // 2:len(b) // 2 + WINDOW], b[len(b) // 4:len(b) // 4 + WINDOW]]
        return list(dict.fromkeys(out))

    def scan(self, roots=(), files=(), own=True, scrub=False, no_scrub=()):
        """The names of the files that hold one of the login's secrets, whole or by a window: every regular file
        under each of ROOTS (links not followed) and each of FILES; the login's own files and keychain skipped
        unless OWN. Names relative to their root, never what matched. SCRUB: each such file is rewritten with
        F7_MARK in place of every secret and window, longest first, through a descriptor opened without following
        a link, so no copy of the login outlives the verdict that names it — except under NO_SCRUB (the arm's box),
        judged by the path as spelt: a folder there is still the arm's to write, and a leftover that swaps one for a
        link would turn the rewrite on a file outside it, the owner's login among them (round 6). A hit there is
        named all the same, and the box is removed whole once the arm ends (drop_box). On the user road (USER, the
        arm's own) a file the runner may not read is read as that user (read_arm_file): the arm's shell reads what its
        CLI wrote 0600, so F7 judges it too (the council-agy-log brief); one that does not read even so is named in
        UNREAD, which fails the arm (f7), never skipped unsaid."""
        self.unread = []
        needles = self.needles()
        if not needles:
            return []
        skip = set() if own else {os.path.realpath(p) for p in self.files + [self.keychain] if p}
        walled = [os.path.abspath(b) + os.sep for b in no_scrub if b]
        hits, seen = [], set()

        def look(path, name):
            if os.path.islink(path):
                return   # a link is never judged: before realpath, which reads it
            try:
                real = os.path.realpath(path)
            except OSError:
                # macOS refuses readlink on a link the caller may not read: agy 1.5's cli.log is a link its user made
                # (the live proof of council-arm-users, 2026-11-14: realpath raised PermissionError here, which lost
                # principal-s7's Gemini papers). A component swapped for such a link since the walk lands here too:
                # the path as spelt stands for it, and the read below never follows a link
                real = os.path.normpath(os.path.abspath(path))
            if real in seen or real in skip:
                return
            if not os.path.isfile(path) and not (self.user and _stat_refused(path)):
                # gone, or no plain file. On the user road a stat the OS refused (a folder on the way the arm's user
                # closed to the runner) is no answer: the read below goes as that user, who sees what its shell saw
                return
            seen.add(real)
            # never a link, never a FIFO an arm swapped in after the test above (it would block): the file as opened
            # is judged, by its own descriptor (round 3); the runner's road reads it whole, as before (no cap)
            data, why = read_arm_file(path, self.user, cap=None)
            if data is None:
                # gone, or swapped for a link or a FIFO since the test above: skipped, as before. Refused even as the
                # arm's user: a file F7 cannot judge (on the runner's road, as before, skipped)
                if self.user and why not in (ARM_FILE_MISSING, ARM_FILE_NOT_PLAIN):
                    self.unread.append(name)
                return
            if any(n in data for n in needles):
                hits.append(name)
                if scrub and not any(os.path.abspath(path).startswith(w) for w in walled):
                    _scrub(path, data, needles)
        for root in roots:
            closed = []   # folders the runner may not list: on the user road, listed again as the arm's user
            onerror = (lambda e: closed.append(e.filename) if isinstance(e, PermissionError) else None) if self.user else None
            for d, dirs, fs in os.walk(root, onerror=onerror):
                for f in fs:
                    look(os.path.join(d, f), os.path.relpath(os.path.join(d, f), root))
            for top in closed:
                top = os.fsdecode(top) if top is not None else None
                if not top:
                    continue
                found, bad = list_as(self.user, top)
                if found is None:
                    self.unread.append(os.path.relpath(top, root) + "/")   # not listed even as the user: unjudged
                    continue
                self.unread += [os.path.relpath(b, root) + "/" for b in bad]
                for q in found:
                    look(q, os.path.relpath(q, root))
        for f in files:
            if f:
                look(f, os.path.basename(f))
        return hits

    def in_text(self, text):
        """Whether TEXT (a paper, a reply) holds one of the secrets, whole or by a window."""
        data = (text or "").encode("utf-8", "replace")
        return any(n in data for n in self.needles())


def _scrub(path, data, needles):
    """PATH rewritten as DATA with F7_MARK for each of NEEDLES, longest first; a link, a non-file or a file that
    cannot be opened left as it is (scan already named it)."""
    for n in sorted(needles, key=len, reverse=True):
        data = data.replace(n, F7_MARK)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return
        os.ftruncate(fd, 0)
        os.write(fd, data)
    except OSError:
        pass
    finally:
        os.close(fd)


def tool_event(cli, e):
    """Whether E, one event of CLI's own log as F5 reads it, is a tool call: Claude's tool_use block, a Codex tool
    item (a command, a patch, a search, an MCP call), an agy tool step."""
    if not isinstance(e, dict):
        return False
    if cli == "claude":
        return e.get("type") == "assistant" and any(isinstance(b, dict) and b.get("type") == "tool_use"
                                                    for b in (e.get("message") or {}).get("content") or [])
    if cli == "codex":
        it = e.get("item")
        return str(e.get("type") or "").startswith("item.") and isinstance(it, dict) and it.get("type") in CODEX_TOOL_ITEMS
    if cli == "agy":
        s = e.get("step_update")
        # a step of a type no probe saw counts as a tool call: the login's check runs at it (the review's S3)
        return e.get("event") == "step_update" and isinstance(s, dict) and not _agy_talk(s)
    return False


class FirstTool:
    """F7's second read: a thread tailing LOG, the CLI's own (a file that may not exist yet), until the first tool
    call in it, when it reads what of CRED is still on disk. FOUND: None while no tool call was seen, else that
    list — empty is the login gone. stop() ends the watch; a tool call it had not reached by then is read late,
    from the whole log, and the login judged as it is then."""

    def __init__(self, cli, log, cred, poll=0.05):
        self.cli, self.log, self.cred, self.poll = cli, log or "", cred, poll   # no log: nothing to read, never a crash
        self.found = None
        self.at = None
        self.late = False
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        pos, buf = 0, b""
        while not self._stop.is_set():
            try:
                with open(self.log, "rb") as f:
                    f.seek(pos)
                    chunk = f.read()
            except OSError:
                chunk = b""
            pos += len(chunk)
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if tool_event(self.cli, e):
                    self.found, self.at = self.cred.present(), round(time.time(), 3)
                    return
            self._stop.wait(self.poll)

    def stop(self):
        self._stop.set()
        self._t.join(5)
        if self.found is None and any(tool_event(self.cli, e) for e in _events(self.log)):
            self.found, self.at, self.late = self.cred.present(), round(time.time(), 3), True
        return self


def f7(cred, first=None, roots=(), files=(), text=None, box=None):
    """F7's verdict on one arm once its CLI ended: (a summary for run.json, [why the arm fails]). A login not kept
    fails the arm when its withdrawal never ran though the CLI made a tool call, when it ran and left something,
    or when anything of it was on disk at the first tool call (FIRST, a FirstTool); every login, kept or not,
    when its strings are in a file under ROOTS or among FILES (the arm's dir, the CLI's own log), or in TEXT — its
    own files counted only once a withdrawal ran (a kept login, or one whose CLI never reached its vendor, is still
    where it was put). Each file holding it is rewritten without it, except under BOX (Credential.scan). On the user
    road a file that did not read even as the arm's user fails the arm too (Credential.unread)."""
    w = cred.withdrawn
    seen = first.found if first else None
    summary = {"kept": cred.keep} if cred.keep else {"withdrawn": w, "at_first_tool": seen,
                                                      "first_tool_t": getattr(first, "at", None),
                                                      "read_late": bool(first and first.late)}
    bad = []
    if not cred.keep:
        if w is None and seen is not None:
            bad.append("the login was never withdrawn, yet the CLI called a tool: no allowed connection to its vendor "
                       "reached the proxy first (F7)")
        elif w is not None and not w.get("ok"):
            bad.append("the login's withdrawal left %s%s (F7)" % (", ".join(w.get("left") or []) or "an error",
                                                                 ": %s" % w["why"] if w.get("why") else ""))
        if seen:
            bad.append("the login was on disk at the first tool call: %s (F7)" % ", ".join(seen))
    if cred.pipe:
        summary["pipe"] = cred.pipe[0]
    hits = cred.scan(roots, files, own=not cred.keep and w is not None, scrub=True, no_scrub=[box] if box else ())
    summary["files_holding_it"] = len(hits)
    if hits:
        bad.append("the login's strings are in %d file(s) the arm left: %s (F7)" % (len(hits), ", ".join(hits[:5])))
    unread = list(getattr(cred, "unread", None) or ())
    if unread:
        # on the user road, a file that did not read even as the arm's user: its own shell may read it, F7 cannot say
        # whether it holds the login (the council-agy-log brief: never skipped unsaid)
        summary["files_unread"] = len(unread)
        bad.append("%d file(s) the arm left did not read, even as %s: %s (F7)" % (len(unread), cred.user, ", ".join(unread[:5])))
    if text and cred.in_text(text):
        summary["paper_holds_it"] = True
        bad.append("the paper holds the login's strings: withheld (F7)")
    return summary, bad


def proxy_env(port):
    """The proxy in both cases (curl reads only the lowercase http_proxy for http URLs: record P2)."""
    url = "http://127.0.0.1:%d" % int(port)
    return {k: url for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")}


def arm_env(cli, box, port, home_env, extra=None, path_first=None, user=None, ports=()):
    """The arm's environment, built from nothing (`env -i` and an allowlist; the third landing review's 21): PATH,
    HOME (the box's), LANG, TMPDIR (the box's), USER, LOGNAME, SHELL, tools_env()'s DEVELOPER_DIR where the Mac needs
    it, the proxy, REGATTA_COUNCIL_ARM (keel's sheep_gate drops an arm's sessionpipe events by it), HOME_ENV (each
    CLI's own: its config dir or home) and EXTRA. Never the session's messaging socket or token, SSH_AUTH_SOCK, a
    login token of the caller's (bar the one HOME_ENV carries), Orca's pane variables or Claude Code's nesting mark.
    USER: the arm's own macOS user (arm_user), named in USER and LOGNAME; else the runner's. PORTS: the arm's own ports
    (ports_env); with none, NO_PROXY is empty."""
    user = user or _user()
    path = [p for p in (path_first if path_first and not os.path.isfile(path_first) else None,
                        "/usr/bin", "/bin", "/usr/sbin", "/sbin", "/opt/homebrew/bin") if p]
    env = {"PATH": ":".join(dict.fromkeys(path)), "HOME": os.path.join(box, "home"), "TMPDIR": os.path.join(box, "tmp"),
           "LANG": os.environ.get("LANG") or "en_US.UTF-8", "USER": user, "LOGNAME": user,
           "SHELL": os.environ.get("SHELL") or "/bin/zsh", "REGATTA_COUNCIL_ARM": "1"}
    env.update(tools_env())
    if os.environ.get("LC_ALL"):
        env["LC_ALL"] = os.environ["LC_ALL"]
    if port:
        env.update(proxy_env(port))
        env["NO_PROXY"] = env["no_proxy"] = ""
    env.update(ports_env(ports))
    if cli == "claude":
        env.update(CLAUDE_CODE_TMPDIR=env["TMPDIR"], CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1")
    env.update(home_env or {})
    env.update(extra or {})
    return env


# ---- the arm's own macOS user (the agy-own-user brief, 2026-11-04; probes/record.md, section U) -----------------
# Where the config names one, an arm runs as a macOS user of its own, through sudo, so the OS refuses it the
# runner's home, its login keychain, its processes and their environments (KERN_PROCARGS2 shows a process's to its
# own user and root alone: probe U3, 0 of the runner's 682 read), beside the seatbelt, not in its place. The runner
# keeps every write it makes today: it builds the box, then shares it to the user by ACL (inherited, so what either
# makes there the other reads, and the runner removes); the CLI runs from a clone beside the box (the runner's sits
# in its 0750 home); the arm's environment goes through `env -i` (sudo resets its own, and keeps HOME); the probe
# runs inside as the user and checks the OS's wall with no seatbelt; the holders are the user's processes. The
# runner's killpg reaches sudo alone (its real uid is the runner's), never the user's processes (probe U1), so a
# kill is sent as the user too. Since council-arm-users (2026-11-14) every arm takes this road where its CLI's key or
# default names a user here (ARM_USER_KEYS below); with neither, that arm runs as the runner, as before.

SUDO = "/usr/bin/sudo"
SUDO_STAND_IN = "REGATTA_FENCE_SUDO"   # a suite's stand-in sudo, honoured for an attended caller only
# Each arm's user, per CLI and per host: `<host>:<user>` lines (the core's host_name()) in that CLI's key, as the
# overlay's fleet-wide table writes every key on every Mac (the landing review's S2: one bare name, or an empty file on a
# Mac without one, refused every agy arm there). Since council-arm-users (2026-11-14) every arm has the road, not the
# Gemini arm alone: the owner, that day, rejected a council guest of its own (the isolation design's S6) for the
# isolation the build runs already have, so the Claude and Codex arms run as the vendor's builder user that
# builder-user makes (wharf-runs), and agy keeps its dedicated account and its key. `<host>:-` keeps a CLI's arm on the
# runner's road on that host. No line for this host: the CLI's builder user (ARM_USER_DEFAULTS) where it exists on this
# Mac, else the runner's road
ARM_USER_KEYS = {"agy": "regatta/council-agy-user", "claude": "regatta/council-claude-user",
                 "codex": "regatta/council-codex-user"}
ARM_USER_KEY = ARM_USER_KEYS["agy"]   # the first key, read as the agy row since 2026-11-04: never renamed
ARM_USER_CLIS = tuple(sorted(ARM_USER_KEYS))
RUNNER_ROAD = "-"   # a line's user meaning "the runner's road here" (no user name is "-")
# the default user per CLI: builder-user's for that vendor (the build runs' own wall). agy has none: its builder,
# `antigravity`, holds a builder keychain the owner kept from the arm (2026-11-05, "Dedicated account"), so the agy arm
# keeps council-arm-user's account and its key
ARM_USER_DEFAULTS = {"claude": "claude", "codex": "codex"}
USER_NAME = re.compile(r"^[a-z_][a-z0-9_.-]{0,31}$")
HOST_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
# A builder host's user (the Argon arm's builder-host and builder-user, wharf-runs) is named for its vendor, has gh
# logged in, a builder keychain and unsandboxed runs: never another CLI's arm's user (the landing review's S1: uid 503
# on the first host was the builder's). Its own CLI's arm may run as it (ARM_USER_DEFAULTS, council-arm-users): the arm
# holds the same vendor login the builder holds, and the seatbelt keeps the arm out of the builder's home as it kept it
# out of the runner's. builder-host's VENDORS keys and builder-user's `claude`; fence.sh fails when builder-host's
# table names one not here
BUILDER_USERS = ("antigravity", "claude", "codex")
AGY_BUILDER = "antigravity"   # the one of them whose home holds agy's builder sign-in (builder_signin_file)
# What a builder's home holds that no dedicated arm account does: agy's builder keychain, codex's shared login, gh's
# login (builder-user writes each). Seen where the runner can read the home; a 0700 home hides them, so the name and
# fleet-ssh tests come first
BUILDER_MARKS = (BUILDER_KC, os.path.join(".codex", "auth.json"), os.path.join(".config", "gh", "hosts.yml"))
_ARM_USER_OK = set()   # users `sudo -n` was seen to reach in this process: asked once, not at every arm
ACE_DIR_RW = "list,add_file,search,add_subdirectory,delete_child,readattr,writeattr,readextattr,writeextattr,readsecurity,delete"
ACE_FILE_RW = "read,write,append,execute,readattr,writeattr,readextattr,writeextattr,readsecurity,delete"
ACE_DIR_RO = "list,search,readattr,readextattr,readsecurity"
ACE_FILE_RO = "read,execute,readattr,readextattr,readsecurity"
ACE_INHERIT = ",file_inherit,directory_inherit"
# what a read-only path denies the arm's user outright: an explicit deny on the item beats its folder's delete_child
# (probed as the user, 2026-11-04: rm, mv and an append refused; the user, no owner, cannot strip it)
ACE_FILE_DENY = "delete,write,append,writeattr,writeextattr,writesecurity,chown"
# a login file in RO (a builder's own agy sign-in, copied in before the box is shared; Codex's auth.json): held read-only,
# but never denied delete, as F7's withdrawal removes it as the arm's user (`rm -f` under sudo_as), which an explicit
# deny would refuse
ACE_LOGIN_DENY = ",".join(a for a in ACE_FILE_DENY.split(",") if a != "delete")
ACE_DIR_DENY = "delete,add_file,add_subdirectory,delete_child,writeattr,writeextattr,writesecurity,chown"


def sudo_bin():
    """/usr/bin/sudo, or a suite's stand-in for an attended caller: a dispatched run that names its own sudo would
    choose the user its arm runs as."""
    f = os.environ.get(SUDO_STAND_IN)
    return f if f and not _common().unattended_caller() else SUDO


def sudo_as(user, argv, env=None):
    """ARGV as USER through sudo, never asking (-n): with ENV, from nothing (`env -i` and ENV), since sudo resets
    the environment itself and keeps the runner's HOME (this Mac's sudoers: env_keep HOME)."""
    pre = [sudo_bin(), "-n", "-u", user, "--"]
    if env is not None:
        pre += ["/usr/bin/env", "-i"] + ["%s=%s" % kv for kv in sorted(env.items())]
    return pre + list(argv)


def wrap_as(argv, profile_path, user, env):
    """ARGV under the seatbelt as USER, its environment ENV: what wrap() is for an arm that has a user of its own.
    ENV holds no secret (arm_env's allowlist): `ps` shows argv to every account."""
    return sudo_as(user, wrap(argv, profile_path), env)


# ---- a login on a pipe, past sudo (council-arm-users, 2026-11-14) ------------------------------------------------------
# sudo closes every descriptor above 2 before it runs the command, and refuses `-C` here (probed on a Mac, 2026-11-14:
# a pipe on fd 3 read "Bad file descriptor" as the arm's user; `sudo -C 4` "you are not permitted to use the -C option"),
# so Claude's login (Q1a: on a pipe, never in the box) cannot ride a pipe into an arm on its own user. It rides stdin
# instead, ahead of the prompt: this trampoline, run as the user under the seatbelt, reads exactly the login's bytes off
# stdin (os.read, so nothing past them is buffered away from the CLI), puts them on a new pipe, closes the write end and
# execs the CLI with the pipe's number in the CLI's variable (CLAUDE_FD) and the rest of stdin as its prompt. The login
# is never in argv (`ps` shows argv to every account), the environment or a file; argv carries its length alone.
PIPE_MAX = 16 * 1024   # bytes: a login longer than this is refused (a pipe's buffer holds it whole before any reader)
PIPE_SRC = r"""import os, sys
var, n = sys.argv[1], int(sys.argv[2])
buf = b""
while len(buf) < n:
    b = os.read(0, n - len(buf))
    if not b:
        sys.stderr.write("fence: the login ended short on stdin\n")
        sys.exit(70)
    buf += b
r, w = os.pipe()
os.write(w, buf)
os.close(w)
buf = None
os.set_inheritable(r, True)
os.execve(sys.argv[3], sys.argv[3:], dict(os.environ, **{var: str(r)}))
"""


def pipe_argv(argv, var, data):
    """ARGV started through PIPE_SRC: the caller writes DATA (the login's bytes) to stdin first, then the CLI's own
    stdin; the CLI finds DATA on the descriptor VAR names. FenceError for DATA too long to sit in a pipe unread."""
    if not data or len(data) > PIPE_MAX:
        raise FenceError("the login is %d bytes: it cannot go on a pipe (1 to %d)" % (len(data or b""), PIPE_MAX))
    return [hook_python(), "-I", "-c", PIPE_SRC, var, str(len(data))] + list(argv)


# ---- what the runner reads of the arm's own files (the council-agy-log brief, 2026-11-09) ----------------------------
# On the user road the arm's CLI writes its files as that user (agy's cli.log: 0600), so the runner may not read them:
# principal-s7's bench lost a SUCCESS paper to "PermissionError: … cli.log". Every read of a file the arm left goes
# through read_arm_file: the runner's own read first, never a link as the file; where the OS refuses it and the arm has a
# user, the same read again as that user (READ_AS_SRC: no shell, `sudo -n`, the interpreter our hook runs with). Why
# not the other road, an ACE for the runner at share_box (it is there, inherited): the arm's user owns every file it
# makes and may take any ACE off its own file (`chmod -N`), or make one outside the box and move it in, so no grant at
# setup holds against it. Reading as the user keeps the wall as it is: the user gets nothing of the runner's (no
# grant, no path, no shell; the bytes come back on a pipe only the runner reads), and the read reaches only what that
# user may read, so a link it planted leads nowhere the runner's own read would.
ARM_READ_CAP = 256 << 20   # bytes: a file larger is not read whole, and says so (F7 then cannot judge it)
ARM_FILE_MISSING = "missing"
ARM_FILE_NOT_PLAIN = "not a plain file"
# run as the arm's user (sys.argv: the path, the cap): a plain file, never a link nor a FIFO, streamed to stdout.
# Exit 3: no such file; 4: not a plain file; 5: refused, its reason on stderr; 6: larger than the cap
READ_AS_SRC = r"""import errno, os, stat, sys
p, cap = sys.argv[1], int(sys.argv[2])
try:
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
except FileNotFoundError:
    sys.exit(3)
except OSError as e:
    try:
        plain = stat.S_ISREG(os.lstat(p).st_mode)
    except OSError:
        plain = True
    sys.stderr.write(e.strerror or type(e).__name__)
    sys.exit(4 if e.errno in (errno.ELOOP, errno.ENOTDIR) or not plain else 5)
if not stat.S_ISREG(os.fstat(fd).st_mode):
    sys.exit(4)
n = 0
while True:
    b = os.read(fd, 1 << 20)
    if not b:
        break
    n += len(b)
    if n > cap:
        sys.exit(6)
    sys.stdout.buffer.write(b)
sys.stdout.buffer.flush()
"""


# run as the arm's user (sys.argv: the folder): every plain file under it (no link, socket or FIFO: the runner's walk
# skips them too), links not followed, each path NUL-ended; a folder
# that does not list even as the user, "!" and its path (an absolute path never starts with "!")
LIST_AS_SRC = r"""import os, stat, sys
out, bad = sys.stdout.buffer, []
for d, ds, fs in os.walk(sys.argv[1], onerror=lambda e: bad.append(e.filename)):
    for f in fs:
        p = os.path.join(d, f)
        try:
            plain = stat.S_ISREG(os.lstat(p).st_mode)
        except FileNotFoundError:
            continue
        except OSError:
            plain = True
        if plain:
            out.write(os.fsencode(p) + b"\0")
for b in bad:
    out.write(b"!" + os.fsencode(b) + b"\0")
out.flush()
"""


def _stat_refused(path):
    """True when the OS refuses PATH's lstat (EACCES, EPERM: a folder on its way closed to the runner), not when it is
    gone."""
    try:
        os.lstat(path)
    except PermissionError:
        return True
    except OSError:
        return False
    return False


def list_as(user, top, timeout=120):
    """([every file under TOP], [folders that did not list]) as USER sees them (LIST_AS_SRC under sudo_as, as read_as
    runs), every path under TOP; (None, why) where the listing did not run. Never raises."""
    top = os.path.normpath(os.path.abspath(top))   # the user's process runs from /: never a relative spelling
    try:
        r = subprocess.run(sudo_as(user, [hook_python(), "-I", "-c", LIST_AS_SRC, top],
                                   {"PATH": "/usr/bin:/bin", "LANG": "C"}),
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, cwd="/")
    except Exception as e:
        return None, "not listed as %s (%s)" % (user, type(e).__name__)
    if r.returncode:
        return None, "not listed as %s (exit %d)" % (user, r.returncode)
    root = os.path.abspath(top) + os.sep
    found, bad = [], []
    for raw in r.stdout.split(b"\0"):
        if not raw:
            continue
        p = os.path.normpath(os.fsdecode(raw[1:] if raw.startswith(b"!") else raw))
        if not (p + os.sep).startswith(root):
            bad.append(p)   # a name outside TOP's spelling: counted as unjudged, never dropped
            continue
        (bad if raw.startswith(b"!") else found).append(p)
    return found, bad


def _read_plain(path, cap):
    """(bytes, None) for PATH read here, never a link nor a FIFO as the file itself; else (None, why), or the OSError the
    open met when the OS refused it (the caller's to try as the user). CAP None: read whole (F7's scan on the runner's
    road, as it always read)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None, ARM_FILE_MISSING
    except PermissionError as e:
        return None, e
    except OSError as e:
        try:
            plain = stat.S_ISREG(os.lstat(path).st_mode)
        except OSError:
            plain = True
        if e.errno in (errno.ELOOP, errno.ENOTDIR) or not plain:
            return None, ARM_FILE_NOT_PLAIN   # a link, or a socket (ENXIO, EOPNOTSUPP): no bytes to judge
        return None, e.strerror or type(e).__name__
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, ARM_FILE_NOT_PLAIN
        if cap is not None and st.st_size > cap:
            return None, "larger than %d bytes" % cap
        with os.fdopen(fd, "rb") as f:
            fd = None
            data = f.read() if cap is None else f.read(cap + 1)
    except OSError as e:
        return None, e.strerror or type(e).__name__
    finally:
        if fd is not None:
            os.close(fd)
    return (data, None) if cap is None or len(data) <= cap else (None, "larger than %d bytes" % cap)


def read_as(user, path, cap=ARM_READ_CAP, timeout=120):
    """(bytes, None) for PATH read as USER (READ_AS_SRC under sudo_as: no shell, never asking, an environment from
    nothing), else (None, why): ARM_FILE_MISSING, ARM_FILE_NOT_PLAIN, or what refused it. Never raises."""
    path = os.path.abspath(path)   # the user's process runs from /: never a relative spelling
    try:
        r = subprocess.run(sudo_as(user, [hook_python(), "-I", "-c", READ_AS_SRC, path, str(int(cap))],
                                   {"PATH": "/usr/bin:/bin", "LANG": "C"}),
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, cwd="/")
    except Exception as e:   # sudo_as reads the core (unattended_caller): a failure there is a read that did not run
        return None, "not read as %s (%s)" % (user, type(e).__name__)
    if r.returncode == 0:
        return r.stdout, None
    if r.returncode == 3:
        return None, ARM_FILE_MISSING
    if r.returncode == 4:
        return None, ARM_FILE_NOT_PLAIN
    if r.returncode == 6:
        return None, "larger than %d bytes" % cap
    err = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
    return None, "not read as %s (exit %d%s)" % (user, r.returncode, ": " + err[-1][:120] if err else "")


def read_arm_file(path, user=None, cap=ARM_READ_CAP):
    """A file an arm left, read by the runner: (bytes, None), else (None, why) — ARM_FILE_MISSING for a file that is not
    there (never a crash), ARM_FILE_NOT_PLAIN for a link, a FIFO or a folder, or what refused it. The runner's own read
    first; where the OS refuses that and USER (the arm's own, arm_user) is given, the read as USER (read_as): what the
    arm's user wrote 0600 is still read, and judged. Never raises."""
    data, why = _read_plain(path, cap)
    if not isinstance(why, OSError):
        return data, why
    if not user:
        return None, why.strerror or type(why).__name__
    return read_as(user, path, ARM_READ_CAP if cap is None else cap)


BOX_USER = "box-user"   # beside a box shared to an arm's user: that user's name, written by the runner


BOX_USER_BAD = False   # box_user's answer for a `box-user` file that is there and does not read


def box_user(box):
    """The arm's user BOX was shared to (the `box-user` file share_box wrote beside it); None where there is no such
    file (the runner's box); BOX_USER_BAD where one is there and does not read (a link, not a plain file, not one name,
    an error): the box was shared to someone, and drop_box leaves it (the landing review's S1). Never raises."""
    path = os.path.join(os.path.dirname(os.path.abspath(box)), BOX_USER)
    try:
        if not os.path.lexists(path):
            return None
        if os.path.islink(path) or not os.path.isfile(path):
            return BOX_USER_BAD
        with open(path) as f:
            who = f.read(64).strip()
    except (OSError, ValueError):
        return BOX_USER_BAD
    return who if USER_NAME.match(who) else BOX_USER_BAD


def _user_exists(name):
    """Whether NAME is a user in this Mac's user database (pwd), never asking sudo."""
    import pwd
    try:
        pwd.getpwnam(name)
        return True
    except KeyError:
        return False


def arm_user_named(cli):
    """The user CLI's key (ARM_USER_KEYS) names for this host, else the CLI's default (ARM_USER_DEFAULTS: its builder
    user, where the user database has it), read from the config and the user database alone (no sudo), or None: the
    CLI is not one in ARM_USER_CLIS, this host's line says `-` (the runner's road), or there is no line for this host
    and no default user here. FenceError where the key is there and does not read: a link whose target is missing, a
    line that is not `<host>:<user>`, two lines for this host — never a reason to run the arm as the runner."""
    if cli not in ARM_USER_CLIS:
        return None
    key = ARM_USER_KEYS[cli]
    lines, why = _common().config_read(key)
    if why:
        raise FenceError("%s does not read (%s): the arm's user is not known" % (key, why))
    if lines is None and (_common().CONFIG / key).is_symlink():
        # a link whose target is missing is a key that is there (config_read reads it as no file, as common's
        # aurora/host check knows): never a reason to run the arm as the runner, nor as the default
        raise FenceError("%s is a link whose target is missing: the arm's user is not known" % key)
    here, names = _common().host_name(), []
    for line in lines or ():
        host, sep, name = line.strip().partition(":")
        if not sep or not HOST_NAME.match(host) or not (USER_NAME.match(name) or name == RUNNER_ROAD):
            raise FenceError("%s holds a line that is not `<host>:<user>`: the arm's user is not known (a key that does "
                             "not read narrows to nothing, never widens)" % key)
        if host == here:
            names.append(name)
    if len(names) > 1:
        raise FenceError("%s names %d users for %s: the arm's user is not known" % (key, len(names), here))
    if names:
        return None if names[0] == RUNNER_ROAD else names[0]
    default = ARM_USER_DEFAULTS.get(cli)
    # a default that is the runner's own login (a Mac whose runner is named `claude`) is the runner's road, as before
    # this road existed; a named line for it is still refused as "the runner" (council-arm-users' round 2)
    return default if default and default != _user() and _user_exists(default) else None


def builder_why(name, home=None):
    """Why NAME is a builder host's user, never an arm's, or None: a vendor name builder-host names its user for, a
    `<host>:<name>@…` line of the owner's regatta/fleet-ssh (builder-host's own line for it), or a builder keychain in
    its home where the runner can see one."""
    if name in BUILDER_USERS:
        return "the builder's user (builder-host names it for its vendor)"
    try:
        lines, why = _common().config_read("regatta/fleet-ssh")
    except Exception as e:
        lines, why = None, type(e).__name__
    if why:
        # a key that only narrows fails closed when it does not read (AGENTS.md, Traps): a builder that only
        # fleet-ssh names would otherwise pass (the build review's round 2)
        return "regatta/fleet-ssh does not read (%s), so it cannot be cleared as no builder's" % why
    if any(re.search(r":%s@" % re.escape(name), l) for l in lines or ()):
        return "a builder host's user (regatta/fleet-ssh names it)"
    for mark in BUILDER_MARKS if home else ():
        if os.path.lexists(os.path.join(home, mark)):
            return "a builder host's user (its home holds %s)" % mark
    return None


def _privileged_group(name, gid):
    """The admin-like group NAME is in (wheel, admin, sudo or root: its primary group, or a listed member), or None.
    A council-arm-user run given a system group's name made it the user's primary group (the build review's round 3)."""
    import grp
    for g in ("wheel", "admin", "sudo", "root"):
        try:
            gr = grp.getgrnam(g)
        except (KeyError, OverflowError):
            continue
        if gr.gr_gid == gid or name in gr.gr_mem:
            return g
    return None


def arm_user(cli):
    """The macOS user CLI's arm runs as, or None (the runner): arm_user_named's. A user named that does not hold — no
    such user, root, the runner, another vendor's builder user (builder_why), an admin, another arm's user, or no
    `sudo -n` to it — is a FenceError: the owner asked for the wall, so no arm runs without it. The CLI's own builder
    user (ARM_USER_DEFAULTS) is no builder_why refusal: the build runs' wall is the council's since 2026-11-14."""
    name = arm_user_named(cli)
    if not name:
        return None
    key = ARM_USER_KEYS[cli]
    own_builder = ARM_USER_DEFAULTS.get(cli) == name   # the CLI's own builder user (council-arm-users)
    import pwd
    try:
        pw = pwd.getpwnam(name)
    except KeyError:
        raise FenceError("%s names %s, and there is no such user on this Mac: the arm is refused, never run as the "
                         "runner" % (key, name))
    if pw.pw_uid in (0, os.getuid()):
        raise FenceError("%s names %s, which is %s: the arm needs a user of its own" % (
            key, name, "root" if pw.pw_uid == 0 else "the runner"))
    why = None if own_builder else builder_why(name, pw.pw_dir)
    if why:
        raise FenceError("%s names %s, %s: the arm needs its own CLI's builder user (builder-user) or a dedicated, empty "
                         "account (wharf's council-arm-user makes one), never another vendor's builder" % (key, name, why))
    priv = _privileged_group(name, pw.pw_gid)
    if priv:
        raise FenceError("%s names %s, which is in the %s group: the arm needs a dedicated, empty account (wharf's "
                         "council-arm-user makes one), never one with an admin's reach" % (key, name, priv))
    for other in ARM_USER_CLIS:
        # one user per arm: each box is shared to its arm's user, so two arms of one user would have only the seatbelt
        # between them, and the council's arms are blind to each other. A key of the other's that does not read is its
        # own arm's refusal
        try:
            shared = other != cli and arm_user_named(other) == name
        except FenceError:
            shared = False
        if shared:
            raise FenceError("%s names %s, which is %s's arm's user too (%s): each arm needs a user of its own, or only "
                             "the seatbelt stands between their boxes" % (key, name, other, ARM_USER_KEYS[other]))
    if name in _ARM_USER_OK:
        return name
    try:
        r = subprocess.run(sudo_as(name, ["/usr/bin/true"]), capture_output=True, stdin=subprocess.DEVNULL, timeout=20,
                           cwd="/")
        code = r.returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        code = type(e).__name__
    if code != 0:
        fix = (" (as root: builder-user %s --runner %s, wharf-runs)" % (name, _user())) if own_builder else ""
        raise FenceError("`sudo -n -u %s` does not run (%s): the runner needs a sudoers rule to that user alone, with no "
                         "password%s" % (name, "exit %d" % code if isinstance(code, int) else code, fix))
    _ARM_USER_OK.add(name)
    return name


def _acl_reason(stderr):
    """chmod's first failure as `<what>: <reason> (<path>)`: macOS writes `chmod: Failed to set ACL on file '<path>':
    <reason>`, and a long path cut at a fixed width hid the reason (a council run, 2026-11-30: the codex arm refused
    with only the box path's start, no reason left). The reason first, then the path, so a cut keeps what matters.
    Lines split on newline alone: chmod ends its lines so, and a file name may hold U+2028 or another separator
    `splitlines` would cut at."""
    line = (stderr or "").strip().split("\n")[0]
    m = re.match(r"chmod: (.*?) '(.*)': (.*)$", line)
    if not m:
        return line[:300]
    return "%s: %s (%s)" % (m.group(1), m.group(3), m.group(2))


def _acl(paths, ace):
    """ACE added to each of PATHS (never through a link: -h), in batches; FenceError naming the first that fails, with
    chmod's reason. A batch chmod refuses (a non-zero exit) is run once more before that, at once; one that cannot start
    or times out refuses at once. Re-adding an ACE a path already holds changes nothing (macOS keeps one copy). Why: one
    such refusal (2026-11-30, the codex arm) did not repeat on the next run or on a scratch copy of the same commit; its
    cause was not read. The retry is said on stderr, which the in-process arms' callers see; on the codex arm's harness
    road council keeps harness's stderr only on a failure, so a retry that passes is not recorded there."""
    paths = list(paths)
    for i in range(0, len(paths), 200):
        r = None
        for attempt in (1, 2):
            try:
                r = subprocess.run(["/bin/chmod", "-h", "+a", ace] + paths[i:i + 200], capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as e:
                raise FenceError("chmod +a: %s" % type(e).__name__)
            if not r.returncode:
                break
            if attempt == 1:
                print("fence: chmod +a %r failed once, run again: %s" % (ace.split(" ")[0], _acl_reason(r.stderr)),
                      file=sys.stderr)
        if r.returncode:
            raise FenceError("chmod +a %r: %s" % (ace.split(" ")[0], _acl_reason(r.stderr)))


def _way_lock(top):
    """An exclusive flock on TOP's `.acl.lock` (the run dir: the runner's 0700 folder, so no arm's user makes it), held
    while one arm's way is put on or taken off: `chmod +a` reads, edits and writes a folder's ACL, and arms of different
    users share the run dir and the phase dir — run in parallel, one user's entry was lost (49 of 150 in a probe; the
    build review's round 2). council's threads and harness's process each open the file, so the lock holds across both.
    None where it cannot be taken: the caller goes on unlocked, as before."""
    import fcntl
    try:
        fd = os.open(os.path.join(top, ".acl.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except OSError:
        return None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        os.close(fd)
        return None
    return fd


def _way_unlock(fd):
    if fd is not None:
        os.close(fd)   # closing the descriptor releases its flock


def _passes(user, folder):
    """USER may search FOLDER, asked as USER (an ACL's entry counts, a mode's bits do not say it). Never raises."""
    try:
        return subprocess.run(sudo_as(user, ["/bin/test", "-x", folder]), capture_output=True, stdin=subprocess.DEVNULL,
                              timeout=20, cwd="/").returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def open_above(dirs, user):
    """Search to USER on DIRS, the closed folders (0700) above a walled council's run dir: Claude Code's scratch root and
    the scope's folder in it (council-papers-walled). They are shared with other runs and sessions, so each entry is held by
    count: a holder keeps a shared lock on the folder's own `.council-way-<user>`, and the last to leave takes the entry off
    (close_above). What it lets USER pass to by a guessed name is what a file's own mode there leaves open; sessions'
    folders are 0700. → what close_above takes; FenceError when it cannot be made, what was put on taken off again."""
    import fcntl
    way = []
    try:
        for d in dirs:
            st = os.lstat(d)
            if st.st_uid != os.getuid() or not stat.S_ISDIR(st.st_mode):
                raise FenceError("%s is not this account's own folder: no way opened to %s" % (d, user))
            fd = os.open(os.path.join(d, ".council-way-%s" % user), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            way.append((fd, d, user))
            fcntl.flock(fd, fcntl.LOCK_SH)   # waits out a last holder's removal
            lock = _way_lock(d)
            try:
                _acl([d], "user:%s allow search" % user)
            finally:
                _way_unlock(lock)
    except OSError as e:
        close_above(way)
        raise FenceError("no way to the scope's scratch folder for %s: %s" % (user, e.strerror or e))
    except FenceError:
        close_above(way)
        raise
    return way


def close_above(way):
    """open_above's entries taken off, each unless another run still holds its folder; the locks given back. Never raises."""
    import fcntl
    for fd, d, user in reversed(way):
        lock = _way_lock(d)   # over the count and the lock's release: two last holders at once never both read "held"
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = subprocess.run(["/bin/chmod", "-h", "-a", "user:%s allow search" % user, d], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=20)
            if r.returncode:
                print("fence: the way to %s stayed open to %s (%s)" % (d, user, _acl_reason(r.stderr)), file=sys.stderr)
        except BlockingIOError:
            pass   # held by another run, which takes the entry off as it ends
        except (OSError, subprocess.SubprocessError) as e:   # said, never raised over the arm's own end
            print("fence: the way to %s stayed open to %s (%s)" % (d, user, type(e).__name__), file=sys.stderr)
        finally:
            _way_unlock(fd)
            _way_unlock(lock)


def open_way(path, user, top):
    """Search to USER on PATH's folders up to TOP (the run dir), each this account's; TOP's parent must be one USER
    passes already (/private/tmp, or a scope's scratch folder while open_above holds it): never a home's or the user's
    temp folder, which a search right would open to USER by any guessed name inside."""
    q, top = os.path.realpath(path), os.path.realpath(top)
    if not (q == top or q.startswith(top + os.sep)):
        raise FenceError("%s is not under the run dir %s: no way opened to %s" % (q, top, user))
    parent = os.path.dirname(top)
    if parent in homes() or parent == _usertmp() or not (os.stat(parent).st_mode & 0o001 or _passes(user, parent)):
        raise FenceError("the run dir %s sits in %s, which %s cannot pass and must not be opened to it" % (top, parent, user))
    way = []
    while True:
        st = os.lstat(q)
        if st.st_uid != os.getuid() or not stat.S_ISDIR(st.st_mode):
            raise FenceError("%s is not this account's own folder: no way opened to %s" % (q, user))
        if q in homes() or q == _usertmp():
            raise FenceError("%s is a home or the runner's temp folder: never opened to %s" % (q, user))
        way.append(q)
        if q == top:
            break
        q = os.path.dirname(q)
    lock = _way_lock(top)
    try:
        _acl(way, "user:%s allow search" % user)
    finally:
        _way_unlock(lock)
    return way


def close_way(path, user, top):
    """open_way's search entries taken off PATH's folders up to TOP again (never through a link), once the verb whose
    arms used them is done: left on, they let any process of USER pass into every earlier run dir by a guessed name (the
    landing review's S2). Folders gone or entries absent are skipped. Never raises."""
    try:
        q, top = os.path.realpath(path), os.path.realpath(top)
        if not (q == top or q.startswith(top + os.sep)):
            return
        lock = _way_lock(top)   # open_way's lock: a removal is the same read, edit and write
        try:
            while True:
                if os.path.isdir(q) and not os.path.islink(q) and os.lstat(q).st_uid == os.getuid():
                    subprocess.run(["/bin/chmod", "-h", "-a", "user:%s allow search" % user, q], capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=20)
                if q == top:
                    break
                q = os.path.dirname(q)
        finally:
            _way_unlock(lock)
    except Exception as e:
        print("fence: the way to %s stayed open to %s (%s)" % (path, user, type(e).__name__), file=sys.stderr)


def share_box(box, user, ro=(), top=None):
    """BOX, as the runner built it, read and written by USER: every folder and file by ACL, and every folder's ACL
    inherited by what USER or the runner makes in it, so the runner reads and removes what the arm leaves (F7's scan,
    drop_box). RO (the profile's read-only paths: our hook, the scratch configs) read-only and held in place at the
    OS too, by an explicit deny on each and on each folder between it and BOX (ro_ancestors), so the user can neither
    write, rename nor replace one; a read-only path not there yet (agy's sign-in file) is the seatbelt's alone, as no
    ACL refuses a name. A builder's own sign-in file is there already (agy_signin's file road): it is held read-only
    but not denied delete (ACE_LOGIN_DENY), so F7's withdrawal as the user still removes it; so is Codex's
    auth.json (_login_file). TOP: the run dir, up to which the folders above BOX get search (open_way)."""
    box = os.path.realpath(box)
    # recorded before anything is shared: a run that dies from here on leaves a box drop_box knows to clear as that user
    with open(os.path.join(os.path.dirname(box), BOX_USER), "w") as f:
        f.write(user + "\n")
    ro_files = {os.path.realpath(p) for p in ro if not p.endswith("/")}
    ro_dirs = [os.path.realpath(p.rstrip("/")) + os.sep for p in ro if p.endswith("/")]
    is_ro = lambda q: q in ro_files or any((q + os.sep).startswith(d) for d in ro_dirs)
    dirs, files, dirs_ro, files_ro = [], [], [], []
    for dp, ds, fs in os.walk(box):
        (dirs_ro if is_ro(dp) else dirs).append(dp)
        for f in fs:
            q = os.path.join(dp, f)
            if not os.path.islink(q) and os.path.isfile(q):
                (files_ro if is_ro(q) else files).append(q)
    _acl(dirs, "user:%s allow %s%s" % (user, ACE_DIR_RW, ACE_INHERIT))
    _acl(dirs + dirs_ro, "user:%s allow %s%s" % (_user(), ACE_DIR_RW, ACE_INHERIT))
    _acl(files, "user:%s allow %s" % (user, ACE_FILE_RW))
    _acl(dirs_ro, "user:%s allow %s%s" % (user, ACE_DIR_RO, ACE_INHERIT))
    _acl(files_ro, "user:%s allow %s" % (user, ACE_FILE_RO))
    _acl(dirs_ro, "user:%s deny %s" % (user, ACE_DIR_DENY))
    login = [q for q in files_ro if _login_file(q)]
    _acl([q for q in files_ro if q not in login], "user:%s deny %s" % (user, ACE_FILE_DENY))
    _acl(login, "user:%s deny %s" % (user, ACE_LOGIN_DENY))
    anc = [a for a in ro_ancestors(box, ro) if os.path.isdir(a) and not os.path.islink(a)]
    _acl(anc, "user:%s deny delete" % user)   # renamed, a folder would carry its read-only paths away
    open_way(os.path.dirname(box), user, top or os.path.dirname(box))


def _login_file(path):
    """Whether PATH, a read-only path in a box, is a CLI's login file F7 withdraws as the arm's user: agy's sign-in
    file, or Codex's auth.json in its scratch CODEX_HOME (since council-arm-users: the Codex arm on its own user)."""
    return (os.path.basename(path) == AGY_SIGNIN_FILE
            or (os.path.basename(path) == "auth.json" and os.path.basename(os.path.dirname(path)) == ".codex"))


def install_dir(d):
    """Where stage_install puts an arm's CLI: beside the arm's dir D, never in it — F7's scan reads every file under D
    at the arm's end, and agy is one 195 MB binary (the landing review's S2) — named for the arm, so no other arm's
    shares it. drop_box removes it with the box."""
    d = os.path.abspath(d)
    return os.path.join(os.path.dirname(d), ".%s.install" % os.path.basename(d))


def stage_install(binary, d, user):
    """(the path the arm runs, the path its profile reads): install_of's two, cloned into install_dir(D) and read and
    run by USER, never written — the runner's install sits in its own 0750 home. The same files as the runner's road
    reads (the landing review's S2): the binary alone where install_of reads the binary alone (a home's bin folder),
    its whole install folder where it reads the folder (a Homebrew cask's resources beside the binary). A clone on APFS
    (cp -c, no bytes copied), else a copy; links inside a folder are copied as links. A folder already there is
    refused: no arm reuses one."""
    real, inst = install_of(binary)
    root = install_dir(d)
    try:
        os.mkdir(root, 0o700)
    except FileExistsError:
        raise FenceError("the install folder %s is there already: no arm reuses one" % root)
    except OSError as e:
        raise FenceError("the install folder %s could not be made (%s)" % (root, type(e).__name__))
    alone = inst == real
    dst = os.path.join(root, os.path.basename(inst))
    try:
        r = subprocess.run(["/bin/cp", "-c"] + ([] if alone else ["-R"]) + [inst, dst], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=300)
        if r.returncode:
            shutil.rmtree(dst, ignore_errors=True) if os.path.isdir(dst) and not os.path.islink(dst) else None
            if alone:
                shutil.copy2(real, dst)
            else:
                shutil.copytree(inst, dst, symlinks=True)
    except (OSError, subprocess.TimeoutExpired, shutil.Error) as e:
        raise FenceError("the install %s could not be staged for %s (%s)" % (inst, user, type(e).__name__))
    dirs, files = [root], []
    if not alone:
        for dp, ds, fs in os.walk(dst):
            dirs.append(dp)
            files += [os.path.join(dp, f) for f in fs if not os.path.islink(os.path.join(dp, f))]
    else:
        files.append(dst)
    _acl(dirs, "user:%s allow %s" % (user, ACE_DIR_RO))
    _acl(files, "user:%s allow %s" % (user, ACE_FILE_RO))
    run = dst if alone else os.path.join(dst, os.path.relpath(real, inst))
    return run, dst


def _rmtree_ro(root):
    """Remove ROOT even where its subfolders are read-only (0555), never following links."""
    if os.path.isdir(root) and not os.path.islink(root):
        for dp, ds, _ in os.walk(root):
            for x in ds:
                q = os.path.join(dp, x)
                if not os.path.islink(q):
                    try:
                        os.chmod(q, 0o700, follow_symlinks=False)
                    except (OSError, NotImplementedError):
                        pass
        shutil.rmtree(root, ignore_errors=True)


def unstage_install(d):
    """install_dir(D) removed (the runner's own folder, which the arm's user may read and never write). Never raises."""
    _rmtree_ro(install_dir(d))


def render_dir(d):
    """Where stage_render puts an arm's render broker files: beside the arm's dir D (never in D, which F7's scan
    reads), named for the arm so no other arm shares it. ArmBroker and drop_box remove it."""
    d = os.path.abspath(d)
    return os.path.join(os.path.dirname(d), ".%s.render" % os.path.basename(d))


def stage_render(d, files, user):
    """Stage FILES (renderrelay.py and fence.py) and writable private, home, and tmp folders under render_dir(D)
    for USER to run the arm's render broker outside the seatbelt. Refuses a folder already there."""
    root = render_dir(d)
    try:
        os.mkdir(root, 0o700)
    except FileExistsError:
        raise FenceError("the render folder %s is there already: no arm reuses one" % root)
    except OSError as e:
        raise FenceError("the render folder %s could not be made (%s)" % (root, type(e).__name__))
    staged = []
    try:
        for src in files:
            dst = os.path.join(root, os.path.basename(src))
            shutil.copy2(src, dst)
            os.chmod(dst, 0o644)
            staged.append(dst)
        rw = [os.path.join(root, sub) for sub in ("private", "home", "tmp")]
        for sub in rw:
            os.mkdir(sub, 0o700)
        _acl([root], "user:%s allow %s" % (user, ACE_DIR_RO))
        if staged:
            _acl(staged, "user:%s allow read,readattr,readextattr,readsecurity" % user)
        _acl(rw, "user:%s allow %s%s" % (user, ACE_DIR_RW, ACE_INHERIT))
        _acl(rw, "user:%s allow %s%s" % (_user(), ACE_DIR_RW, ACE_INHERIT))
    except BaseException:   # cq: broad-except remove partial stage dir before reraise
        _rmtree_ro(root)
        raise
    return root


def unstage_render(d, user=None):
    """render_dir(D) removed (USER's private, home, and tmp folders first, as USER owns Chrome's files). Never raises."""
    root = render_dir(d)
    if not (os.path.isdir(root) and not os.path.islink(root)):
        return
    if user:
        rw = [os.path.join(root, sub) for sub in ("private", "home", "tmp") if os.path.lexists(os.path.join(root, sub))]
        if rw:
            try:
                subprocess.run(sudo_as(user, ["/bin/rm", "-rf"] + rw), capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=120, cwd="/")
            except (OSError, subprocess.TimeoutExpired):
                pass
    _rmtree_ro(root)


def let_read(path, user):
    """PATH (a profile beside the box) readable by USER, nothing more."""
    _acl([path], "user:%s allow read,readattr" % user)


def user_holders(user):
    """env_holders() as USER sees them: this file's own scan, run as USER (its source on stdin), over USER's
    processes, the only ones whose environment an arm of USER reads. A scan that does not answer is a holder."""
    try:
        with open(os.path.abspath(__file__)) as f:
            src = f.read()
        r = subprocess.run(sudo_as(user, [hook_python(), "-I", "-", "holders"], {"PATH": "/usr/bin:/bin", "LANG": "C"}),
                           input=src, capture_output=True, text=True, timeout=60, cwd="/")
        lines = (r.stdout or "").strip().splitlines()
        out = json.loads(lines[-1]) if r.returncode == 0 and lines else None
        if isinstance(out, dict) and all(isinstance(v, int) for v in out.values()):
            return out
        why = "exit %d" % r.returncode if r.returncode else "no answer"
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        why = type(e).__name__
    return {"(%s's processes did not read: %s)" % (user, why): 1}


def kill_as(user, pgid):
    """SIGKILL to process group PGID as USER: the runner's own killpg reaches the group's sudo alone (probe U1).
    Never raises."""
    try:
        subprocess.run(sudo_as(user, ["/bin/kill", "-KILL", "--", "-%d" % int(pgid)]), capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=20, cwd="/")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass


# ---- what any same-user process's environment shows an arm (the fourth landing review, finding 1) ----------
# An arm reads the environment every process of its user started with, its ancestors included, through sysctl
# KERN_PROCARGS2: no seatbelt rule closes it ((deny sysctl-read) and (deny process-info*) were probed and do not).
# So council and harness re-exec themselves from nothing (reexec_clean: no credential-named variable on their own
# start, the ones they need on a pipe), and F4's start probe refuses while any process of the user holds a
# credential-named variable (env_holders: names only, never a value). The doc's "Limits named" says what is left.

CTL_KERN, KERN_ARGMAX, KERN_PROCARGS2 = 1, 8, 49
CLEAN_KEEP = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "TERM", "TERM_PROGRAM", "TZ",
              # agy's home: a path, no credential; account's tenancy and _home_agy read it (round 6), never the arm
              "GEMINI_CLI_HOME",
              "__CF_USER_TEXT_ENCODING", "__PYVENV_LAUNCHER__")   # what macOS's Python sets in itself at every start
CLEAN_MARK = "REGATTA_FENCE_CLEAN"   # set on the one re-exec: never a second (round 1: a whole-dict test looped)
CLEAN_PREFIXES = ("LC_", "COUNCIL_", "HARNESS_", "STUB_", "GATE_", "REGATTA_", "DISPATCH_", "CLAUDE_", "GIT_", "CODEX_",
                  "AUTOFINISH_CALLER_", "PLAN_")
CLEAN_PIPE = "REGATTA_FENCE_PIPE"   # the fd the parent's credentials arrive on, read once into PIPED
HOLDERS_STAND_IN = "REGATTA_FENCE_HOLDERS"   # a suite's file of names, honoured for an attended caller only
PIPED = {}


_LIBC = []


def _libc():
    import ctypes
    import ctypes.util
    if not _LIBC:
        _LIBC.append(ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True))
    return _LIBC[0]


def _sysctl_procargs(pid, cap, buf=None):
    import ctypes
    libc = _libc()
    mib = (ctypes.c_int * 3)(CTL_KERN, KERN_PROCARGS2, pid)
    # the scan's own buffer, reused across its processes (round 1: a MiB each; round 2: never one kept per thread)
    buf = buf if buf is not None else ctypes.create_string_buffer(cap)
    size = ctypes.c_size_t(cap)
    if libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0) != 0:
        return None
    return buf.raw[:size.value]


def _argmax():
    import ctypes
    libc = _libc()
    mib = (ctypes.c_int * 2)(CTL_KERN, KERN_ARGMAX)
    v = ctypes.c_int(0)
    size = ctypes.c_size_t(ctypes.sizeof(v))
    libc.sysctl(mib, 2, ctypes.byref(v), ctypes.byref(size), None, 0)
    return v.value or (1 << 20)


def env_names(pid, cap=None, buf=None):
    """The names of the variables process PID started with, as KERN_PROCARGS2 shows them to any process of its
    user, an arm's shell included; None when it does not read (another user's, gone, off macOS). Never a value.
    The kernel shows no environment for Apple's own system binaries (/bin/sleep, /bin/sh: round 1's probe)."""
    # This is the council's Seatbelt/F7 probe, not a Linux vendor-builder prerequisite.
    if sys.platform != "darwin":
        return None
    try:
        raw = _sysctl_procargs(pid, cap or _argmax(), buf)
    except (OSError, ValueError, AttributeError):
        return None
    if not raw or len(raw) < 4:
        return None
    return _env_from_procargs(raw)


_ASSIGN = re.compile(rb"^([^=\0]+)=")   # any name an exec environment can hold (round 3: MY-TOKEN too)
# what every gated session starts with, a credential by name alone: the core's GH_NO_TOKEN (the literal: fence.py runs
# without the core) and a git config key naming a credential helper. Any other KEY_<n> stays named: an
# http.<url>.extraheader's pair holds a login (vendor-github-parity-redo S4)
NO_CREDENTIAL = re.compile(rb"GH_TOKEN=gh-gate|GIT_CONFIG_KEY_[0-9]+=(?i:credential\.(?:.+\.)?helper)", re.S)


def _env_from_procargs(raw):
    """The NAME of every NAME=… string after the exec path, as an arm's parser would take them: never counted from
    argc, since a process that retitles itself (libuv's process.title) zero-fills its argv area and an argc count
    then stops early while the raw bytes still hold every variable (round 2). An argument shaped like an
    assignment counts too: the safe side. What NO_CREDENTIAL matches is left out."""
    rest = raw[4:]
    i = rest.find(b"\0") + 1      # past the exec path
    out = []
    for e in rest[i:].split(b"\0"):
        m = _ASSIGN.match(e)
        if m and not NO_CREDENTIAL.fullmatch(e):
            out.append(m.group(1).decode("utf-8", "surrogateescape"))
    return out


def env_holders():
    """{name: processes} of the credential-named variables (SECRET_KEY) any process of this user holds, as an arm
    would read them: names only. REGATTA_FENCE_HOLDERS (a file of names, one a line) stands in for a suite, never
    for an unattended caller: a fence a dispatched run could switch off is none."""
    stand_in = os.environ.get(HOLDERS_STAND_IN)
    if stand_in and not _common().unattended_caller():
        try:
            names = [x.strip() for x in open(stand_in) if x.strip()]
        except OSError:
            names = ["(%s does not read)" % HOLDERS_STAND_IN]
        return {n: 1 for n in names}
    if sys.platform != "darwin":
        return {}
    try:
        r = subprocess.run(["/bin/ps", "-axo", "pid=,uid="], capture_output=True, text=True, timeout=20)
        pids = [int(a) for a, b in (l.split() for l in r.stdout.splitlines() if len(l.split()) == 2)
                if int(b) == os.getuid()]
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"(the process list does not read)": 1}
    if os.getpid() not in pids or env_names(os.getpid()) is None:
        # a list without this very process, or a read that fails even on it, reads nothing: no holder is known
        return {"(the process list or KERN_PROCARGS2 does not read here)": 1}
    import ctypes
    cap = _argmax()
    buf = ctypes.create_string_buffer(cap)
    out = {}
    for pid in pids:
        for n in set(env_names(pid, cap, buf) or ()):
            if SECRET_KEY.search(n) and n not in FD_NAMES and n not in NON_SECRET_HOLDER_NAMES:
                out[n] = out.get(n, 0) + 1
    return out


# the Claude arm's own variables naming the fd its login is read from: a number, never a credential (round 1: the
# arms refused each other while opus's claude ran)
FD_NAMES = ("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", "CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR")
# agy's boolean switch forcing file-based token storage (login_road.AGY_FORCE_FILE_ENV; kept literal so fence.py
# still runs standalone on stdin under python3 -I for user_holders()): "1"/"true", never a credential
NON_SECRET_HOLDER_NAMES = ("AGY_CLI_FORCE_FILE_TOKEN_STORAGE",)
# git's config by environment, which the gh gate's launchers set: git refuses a COUNT whose keys are gone, so clean_env
# drops the three together (vendor-github-parity-redo S4)
GIT_PAIR_RE = re.compile(r"GIT_CONFIG_(?:COUNT|(?:KEY|VALUE)_[0-9]+)\Z")


def is_stand_in(path):
    """True when PATH is a suite's stand-in: a `#!` script that is no node launcher (npm installs the CLIs so). The
    three CLIs are compiled binaries where this was built; a copy of one is the real CLI (round 4)."""
    try:
        with open(os.path.realpath(shutil.which(path) or path), "rb") as fh:
            line = fh.readline(200)
    except OSError:
        return False
    return line.startswith(b"#!") and b"node" not in line


def stand_in_holders(binary, name):
    """The suite's stand-in list (REGATTA_FENCE_HOLDERS) for an arm whose CLI is a stand-in — BINARY is not NAME
    on PATH — attended or not: no vendor is reached there, so no credential could leave by it. None otherwise:
    the probe reads every process (env_holders' own rule, attended only)."""
    f = os.environ.get(HOLDERS_STAND_IN)
    real = shutil.which(name)
    mine = os.path.realpath(shutil.which(binary) or binary)   # a bare name resolved on PATH, as install_of does
    if not f or (real and os.path.realpath(real) == mine):
        return None
    script = is_stand_in(mine)
    if not script:
        # the three CLIs are compiled binaries: a copy of one elsewhere is the real CLI, never a stand-in (round 2)
        return None
    try:
        return {n: 1 for n in (x.strip() for x in open(f)) if n}
    except OSError:
        return {"(%s does not read)" % HOLDERS_STAND_IN: 1}


def holders_why(holders=None, user=None):
    """F4's refusal while any process of the arm's user (USER, else this one) holds a credential-named variable an
    arm could read, or None."""
    h = env_holders() if holders is None else holders
    if not h:
        return None
    return ("processes of %s hold credential-named variables an arm reads through sysctl (KERN_PROCARGS2), "
            "which no seatbelt rule closes: %s — no arm starts while one does (the fourth landing review, finding 1)"
            % ("the arm's user %s" % user if user else "this user", ", ".join("%s in %d" % kv for kv in sorted(h.items()))))


def clean_env(environ=None):
    """ENVIRON (the caller's) cut to the allowlist and with no credential-named variable: what reexec_clean starts
    from."""
    environ = os.environ if environ is None else environ
    return {k: v for k, v in environ.items()
            if (k in CLEAN_KEEP or k.startswith(CLEAN_PREFIXES)) and not SECRET_KEY.search(k) and not GIT_PAIR_RE.match(k)}


def reexec_clean(argv, pipe=()):
    """Run this program again from nothing unless its environment is clean already: env -i, the allowlist
    (clean_env), and the variables PIPE names, which it needs, on a pipe (CLEAN_PIPE names the fd) rather than in
    its environment, where KERN_PROCARGS2 would show them to an arm (the fourth landing review, finding 1). In the
    clean run, the pipe is read into PIPED. ARGV: the program and its arguments (sys.argv)."""
    fd = os.environ.pop(CLEAN_PIPE, None)   # read once, here: a child given the number would read another fd
    if fd and fd.isdigit():
        try:
            with os.fdopen(int(fd), "r") as f:
                PIPED.update(json.load(f))
        except (OSError, ValueError):
            pass
    if os.environ.get(CLEAN_MARK) == "1":
        # re-exec'd once already: never again (round 2). A credential-named variable here came back by the start
        # itself, or a caller set the mark to skip the cut: either way the fence cannot say what an arm reads
        back = sorted(k for k in os.environ if SECRET_KEY.search(k) or not (k in CLEAN_KEEP or k.startswith(CLEAN_PREFIXES)))
        if back:
            raise FenceError("this process's start environment holds %s after its clean re-exec: an arm would read "
                             "it through sysctl (names only here)" % ", ".join(back))
        return
    env = clean_env()
    env[CLEAN_MARK] = "1"
    secrets = {k: os.environ[k] for k in pipe if os.environ.get(k)}
    secrets.update({k: v for k, v in PIPED.items() if k in pipe and k not in secrets})
    if secrets:
        r, w = os.pipe()
        data = json.dumps(secrets).encode()
        if len(data) > 60000:
            raise FenceError("the credentials to pipe are %d bytes, past one pipe's buffer" % len(data))
        os.write(w, data)
        os.close(w)
        os.set_inheritable(r, True)
        env[CLEAN_PIPE] = str(r)
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, [sys.executable] + list(argv), env)


# ---- the gates: each CLI's own listing, no model call --------------------------------------------

def _listing(argv, env, cwd=None, timeout=60, fds=()):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, env=env, cwd=cwd, stdin=subprocess.DEVNULL, timeout=timeout,
                           pass_fds=tuple(fds))
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "`%s` did not answer (%s)" % (" ".join(argv[-3:]), type(e).__name__)
    if r.returncode:
        tail = ((r.stderr or r.stdout) or "").strip().splitlines()
        return None, "`%s` exit %d%s" % (" ".join(argv[-3:]), r.returncode, ": %s" % tail[-1][:160] if tail else "")
    return r.stdout, None


def features_diff(listing):
    """`codex features list`'s text against the pinned CODEX_FEATURES: {"on": names on, "new": on and never judged,
    "gone": judged and no longer on (dropped, removed or off by default now)}, or None when LISTING is not the table
    (no feature on). A removed feature is no feature. The S5 re-probe prints it; codex_features refuses on "new"."""
    rows = [l.split() for l in (listing or "").splitlines() if l.strip()]
    on = [r[0] for r in rows if len(r) >= 3 and r[-1] == "true" and r[1] != "removed"]
    if not on:
        return None
    # a default-off row was judged off, never on: one that reads on is new until judged again, as before S7
    return {"on": on, "new": [n for n in on if n not in CODEX_FEATURES or n in CODEX_DEFAULT_OFF],
            "gone": sorted(n for n in CODEX_FEATURES if n not in on and n not in CODEX_DEFAULT_OFF)}


def codex_features(env, codex="codex", cwd=None):
    """(None, None) when every feature `codex features list` shows on is judged in CODEX_FEATURES, else
    (unjudged names, why), or (None, why) when the list does not read. A removed feature is no feature."""
    out, why = _listing([codex, "features", "list"], env, cwd)
    if out is None:
        return None, why
    diff = features_diff(out)
    if diff is None:
        return None, "`codex features list` printed no feature that is on: not the table this check reads"
    new = diff["new"]
    if new:
        return new, "Codex has features on that no one judged (%s): the arm is refused %s" % (
            ", ".join(new), new_features_until(new))
    return None, None


def new_features_until(new):
    """What ends the refusal of NEW (features_diff's "new"): a name the table lacks is named in it; a default-off row
    that reads on is already named, so it is judged again and leaves CODEX_DEFAULT_OFF (S7's build review)."""
    unnamed = [n for n in new if n not in CODEX_FEATURES]
    reopened = [n for n in new if n in CODEX_FEATURES]
    return "; ".join(
        ([("until fence.CODEX_FEATURES names each" + (" of %s" % ", ".join(unnamed) if reopened else ""))]
         if unnamed else [])
        + (["until %s, judged off by default and now on, is judged again and taken out of fence.CODEX_DEFAULT_OFF"
            % ", ".join(reopened)] if reopened else []))


def codex_off(use="arm"):
    """The features USE's column of CODEX_FEATURES turns off, in the table's order."""
    i = CODEX_USES.index(use)
    return [n for n, verdicts in CODEX_FEATURES.items() if verdicts[i] == OFF]


def codex_flags(use="arm"):
    """`--disable` for every feature USE's column judges off: hygiene (CODEX_FEATURES' comment). A tuple or list is
    the form before S7, extra names off beside the arm's column, kept while a caller loaded before it may still pass
    one (AGENTS.md's rename trap: a harness process holds its old research_argv while fence.py moves under it)."""
    off = codex_off("arm") + [n for n in use if n not in codex_off("arm")] if isinstance(use, (tuple, list)) \
        else codex_off(use)
    return [x for n in dict.fromkeys(off) for x in ("--disable", n)]


def codex_closed(use):
    """The folders USE closes beyond its generator's rows: CODEX_ARM_CLOSED for the vendor wall, read when called."""
    CODEX_USES.index(use)   # an unknown use raises, as codex_off does: never a silent ()
    return tuple(CODEX_ARM_CLOSED) if use == "vendor" else ()


def claude_mcp(env, claude="claude", cwd=None, fds=()):
    """(servers, None): every MCP server `claude mcp list` names under the scratch config dir, the account's
    connectors and the copy's .mcp.json included, bar CLAUDE_MCP_SAFE; or (None, why) when it does not read. FDS:
    the login's pipe (ENV names it), which the account's connectors need."""
    out, why = _listing([claude, "mcp", "list"], env, cwd, timeout=CLAUDE_MCP_TIMEOUT, fds=fds)
    if out is None:
        return None, why
    return mcp_servers(out)


CLAUDE_MCP_TIMEOUT = 90   # s `claude mcp list` has: the account's connectors answer over the network


def mcp_servers(out: str) -> tuple:
    """`claude mcp list`'s text OUT read as claude_mcp reads it: (servers, None), or (None, why) for a line this gate
    cannot read. Council reads its listing through vendorbox.listing and judges it here."""
    servers = []
    for line in out.splitlines():
        x = line.strip()
        if not x or x.startswith(CLAUDE_MCP_CHATTER):
            continue
        m = re.match(r"^(.+?): (\S.*?) - ", x)
        if not m:
            # a line this gate cannot read may be a server it would miss: refused, never read as none (the fourth
            # landing review, finding 8: a new format read as no servers, and the arm kept Bash beside them)
            return None, "`claude mcp list` printed a line this gate cannot read (%r): the arm is refused" % x[:120]
        if m.group(1) not in CLAUDE_MCP_SAFE:
            servers.append(m.group(1))
    return servers, None


# ---- F5: the record, from each CLI's own log ---------------------------------------------------

# Codex's item kinds (OpenAI's documented names): the reply, its reasoning, the shell, its patches and the web
CODEX_ITEMS = ("agent_message", "reasoning", "command_execution", "file_change", "web_search", "todo_list", "error")
CAP = 200


def _events(path):
    if not path:
        return   # no log (a Codex arm whose raw result F7 withheld): no events, never a TypeError (the landing review)
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict):
                    yield e
    except OSError:
        return


def record(cli, log, tools=None, research=False, read_only=False):
    """F5, from CLI's own log at LOG: {"readable", "tools": {name: count}, "commands": [...], "denied": [...],
    "bad": [why...], "result": the CLI's last result event}. TOOLS: the names the start allowed (Claude). An arm
    fails on an unreadable log, a tool or item the start did not allow (a connector, a browser, a sub-agent), or an
    agy step outside our hook's allowlist that the hook did not deny. RESEARCH off: a web step that ran fails it too
    (agy's search_web or read_url_content that our hook did not deny, Codex's web_search item), so a CLI that
    stops asking the hook, or a renamed flag, is caught rather than read as allowed (round 6's third review).
    Paths are not judged: the kernel refused what it refused."""
    rec = {"readable": False, "tools": {}, "commands": [], "denied": [], "bad": [], "result": None}
    if not log or not os.path.isfile(log):
        rec["bad"].append("no log at %s" % log)
        return rec
    n = 0
    for e in _events(log):
        n += 1
        if cli == "claude":
            _claude_event(e, rec, tools or ())
        elif cli == "codex":
            _codex_event(e, rec)
        elif cli == "agy":
            _agy_event(e, rec)
    rec["readable"] = n > 0
    if not n:
        rec["bad"].append("the log %s holds no event" % log)
    for name in (rec.pop("_outside", None) or {}).values():
        # no refusal read back for it: it may have run (fail closed). "cut" names it too, and nothing else in "bad":
        # a reader of a log the timeout ended may call it unproven rather than broken (council fences). Its words are
        # its own, never a returned call's ("claude used …"): that reader drops "cut" reasons by text (S5's round 4)
        why = "claude called %s, a tool the start did not allow, and its log holds no result for it" % name
        rec["bad"].append(why)
        rec.setdefault("cut", []).append(why)
    if cli == "agy":
        _agy_judge(rec, research, read_only=read_only)
    if cli == "codex" and not research and rec["tools"].get("web_search"):
        rec["bad"].append("codex ran web_search with research off: the start turned it off")
    rec["commands"] = rec["commands"][:CAP]
    return rec


def _count(rec, name):
    rec["tools"][name] = rec["tools"].get(name, 0) + 1


# claude's own tool_use_error for a name outside --tools (2.1.316), as its result begins: a tool that ran and erred
# with the phrase somewhere in its text is not this
CLAUDE_REFUSED = r"<tool_use_error>Error: No such tool available: %s(?:\.|</tool_use_error>)"


def _claude_event(e, rec, allowed):
    t = e.get("type")
    if t == "system" and e.get("subtype") == "init":
        extra = [x for x in e.get("tools") or [] if x not in allowed]
        if extra:
            rec["bad"].append("claude's init lists tools the start did not allow: %s" % ", ".join(extra)[:200])
        servers = [s.get("name") if isinstance(s, dict) else str(s) for s in e.get("mcp_servers") or []]
        if servers:
            rec["bad"].append("claude's init lists MCP servers: %s" % ", ".join(map(str, servers))[:200])
    elif t == "user":
        # a call outside the start's tools that claude refused itself (S5's live turn: "No such tool available:
        # Agent. Agent is disabled for this session") is a denial, as our hook's are for agy; any other result runs
        for b in (e.get("message") or {}).get("content") or []:
            pending = rec.get("_outside") or {}
            if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                name = pending.pop(b["tool_use_id"])
                if b.get("is_error") and re.match(CLAUDE_REFUSED % re.escape(name), _text(b.get("content")).lstrip()):
                    rec["denied"].append(name)
                else:
                    rec["bad"].append("claude used %s, a tool the start did not allow" % name)
    elif t == "assistant":
        for b in (e.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                name = str(b.get("name") or "?")
                _count(rec, name)
                if name not in allowed:
                    rec.setdefault("_outside", {})[b.get("id") or "?%d" % len(rec.get("_outside") or {})] = name
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                c = inp.get("command") or inp.get("url") or inp.get("file_path") or inp.get("pattern")
                if c:
                    rec["commands"].append("%s: %s" % (name, str(c)[:400]))
    elif t == "result":
        rec["result"] = e


def _codex_event(e, rec):
    t = str(e.get("type") or "")
    if t in ("turn.failed", "error"):
        inner = e.get("error")
        rec.setdefault("errors", []).append(str(e.get("message") or (inner.get("message") if isinstance(inner, dict) else inner))[:300])
    if not t.startswith("item."):
        return
    it = e.get("item")
    if not isinstance(it, dict):
        return
    kind = str(it.get("type") or "?")
    if t == "item.completed" or kind == "command_execution":
        key = (it.get("id"), kind)
        if key in rec.setdefault("_seen", set()):
            return
        rec["_seen"].add(key)
        _count(rec, kind)
    if kind not in CODEX_ITEMS:
        why = "codex's turn held %s, an item the start turned off" % kind
        if why not in rec["bad"]:
            rec["bad"].append(why)
    if kind == "command_execution" and it.get("command"):
        rec["commands"].append(str(it["command"])[:400])


# agy's step types that are no tool call, as the S0–S5 probes' logs show them; any other type, bar a bare AGY_BARE_STEPS step
# (below), is no step F5 may skip
# `error_message` is agy's own note of an upstream error it then got past (a 503 at step 22 of a 25-step run that went
# on to a whole answer: probes section X3); it runs nothing, and its text is the result's `error`. The record keeps in
# rec["upstream"] whether the run's last step is a DONE reply after the last such error, with no step of unknown place, so a caller can tell a recovered error
# from one that ended the run
AGY_TALK_STEPS = ("agent_response", "system_message", "user_input", "error_message")
# agy 1.5.14's `checkpoint` is its context checkpoint, logged mid-run once the context grows (issue-loop's council, 2026-11-21:
# one step, index 56 of 116, DONE, ~100 s, carrying only `usage`, and the run went on to SUCCESS). It runs nothing, so it is
# talk only while every key it carries is one a step without a tool was seen to carry: a tool_name, a tool_info, or any key
# no probe saw (agy renamed its tool field once: 1.4.11's toolCall) is a tool no one judged, and fails the arm
AGY_BARE_STEPS = ("checkpoint",)
AGY_BARE_KEYS = frozenset(("conversation_id", "duration_seconds", "state", "step_index", "step_type", "usage"))


def _agy_talk(s):
    """Whether agy step S runs nothing: a talk step, or a bare step (AGY_BARE_STEPS) whose keys are all AGY_BARE_KEYS."""
    t = s.get("step_type")
    return t in AGY_TALK_STEPS or (t in AGY_BARE_STEPS and set(s) <= AGY_BARE_KEYS)


def _agy_error(err):
    """A step's error as its message: agy logs {'type', 'message'} (probes/s5/fences-3), and a fixture its repr. Read
    whole, so a denial is our hook's only when the message is exactly its (the seventh landing review: a substring
    match took an echoed argument for one)."""
    if isinstance(err, str) and err.startswith("{"):
        try:
            import ast
            err = ast.literal_eval(err)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            pass
    if isinstance(err, dict):
        return str(err.get("message") or "")
    return str(err or "")


def _agy_event(e, rec):
    if e.get("event") == "step_update" and isinstance(e.get("step_update"), dict):
        s = e["step_update"]
        idx = s.get("step_index")
        if isinstance(idx, int):
            rec.setdefault("_order", {})[idx] = (s.get("step_type"), s.get("state"))   # every step, in index order: where the run ended
        else:
            rec["_unindexed"] = True   # a step with no place in the order: where the run ended cannot be told
        if _agy_talk(s):
            return
        if s.get("step_type") == "subagent":
            # agy 1.5.25's invoke_subagent (its image-generator, a brand sounding's council, 2026-12-06): judged in
            # _agy_judge on the step's LAST update, since agy streams ACTIVE (naming the subagents) before the outcome.
            # The owner's D1 A, 2026-12-06: only an unstarted one passes; any other fails the arm.
            if idx is None:
                # unindexed steps would share one key, a later update hiding one that ran (the landing review): fail it
                why = "agy's subagent step has no index: F5 cannot tell its updates from another's"
                if why not in rec["bad"]:
                    rec["bad"].append(why)
                return
            rec.setdefault("_subagents", {})[str(idx)] = (s.get("state"), s.get("subagent_info"))
            return
        if s.get("step_type") != "tool":
            # skipped, it would be a tool no one judged (the fourth landing review's S3): the arm fails, named
            why = "agy's step type %r is none the probes saw: F5 cannot judge it" % s.get("step_type")
            if why not in rec["bad"]:
                rec["bad"].append(why)
            return
        steps = rec.setdefault("_steps", {})
        info = s.get("tool_info") if isinstance(s.get("tool_info"), dict) else {}
        idx = s.get("step_index")
        steps[idx if idx is not None else ("no index", len(steps))] = (str(s.get("tool_name") or "?"), s.get("state"),
                                                                       _agy_error(info.get("error")),
                                                                       str(info.get("parameters") or "")[:400])
    elif e.get("event") == "result":
        rec["result"] = e.get("result")


_AGY_HOOK = []
_AGY_HOOK_LOCK = threading.Lock()


def agy_hook():
    """Our agy hook, beside this file: its ALLOW and REASON are the list F5 judges by. Loaded once, under a lock:
    two agy arms end together from fan()'s threads, and two loads at once can drop one's module (gate's _jev_module,
    the same race; round 6's fourth review)."""
    with _AGY_HOOK_LOCK:
        if not _AGY_HOOK:
            _AGY_HOOK.append(_common().load_source("agy_hook", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                             "agy_hook.py")))
        return _AGY_HOOK[0]


def _agy_subagent_ran(info):
    """Whether a subagent step's subagent_info names any subagent: agy logs it as a dict's repr, {'subagents': [...]}.
    Anything that does not read as exactly that dict with an empty list counts as one that ran (fail closed)."""
    if isinstance(info, str):
        try:
            import ast
            info = ast.literal_eval(info)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            return True
    return not (isinstance(info, dict) and set(info) == {"subagents"} and info["subagents"] == [])


def _agy_judge(rec, research=False, read_only=False):
    hook = agy_hook()
    # A subagent step ran nothing only when its last update is ERROR and names no subagent (the 2026-12-06 run: agy's
    # image-generator was invoked, ended ERROR in 5 s, `{'subagents': []}`). Any other one is a second agent F5 never
    # judged: it fails the arm, as an unseen step type always did.
    for idx, (state, info) in sorted((rec.pop("_subagents", None) or {}).items()):
        if state == "ERROR" and not _agy_subagent_ran(info):
            rec.setdefault("subagents_unstarted", []).append(idx)
        else:
            why = "agy's subagent step %s (%s) started a subagent F5 cannot judge" % (idx, state)
            if why not in rec["bad"]:
                rec["bad"].append(why)
    order = rec.pop("_order", None) or {}
    unindexed = rec.pop("_unindexed", False)
    errors = sorted(i for i, (t, _) in order.items() if t == "error_message")
    if errors:
        # a whole reply ends the run: the LAST indexed step is an agent_response that is DONE (agy streams one ACTIVE first,
        # and a run cut mid-reply ends on that), and no step of unknown place may have come after it
        last = max(order)
        rec["upstream"] = {"errors": errors, "ended_on_reply": order[last] == ("agent_response", "DONE") and not unindexed}
    # in the order they ran: an int index by number, before any step agy logged without one
    for _, (name, state, err, params) in sorted(rec.pop("_steps", {}).items(), key=lambda kv: (
            (0, kv[0], "") if isinstance(kv[0], int) else (1, 0, str(kv[0])))):
        _count(rec, name)
        ours = state == "ERROR" and err == "tool call denied by pre-tool hook: " + hook.REASON   # whole (review 7)
        if ours:
            rec["denied"].append(name)
        elif not research and name in hook.WEB:
            # the hook allows these only with --research: one that ran without it was never put to the hook
            rec["bad"].append("agy's web step %s (%s) ran with research off: our hook did not deny it" % (name, state))
        elif read_only and name in getattr(hook, "WRITES", ()):
            rec["bad"].append("agy's write step %s (%s) ran in read-only mode: our hook did not deny it" % (name, state))
        elif name not in hook.ALLOW:
            # ACTIVE as its last state too: a step still running, or not yet judged by our hook (agy writes ACTIVE
            # before the hook's ERROR: probes/s5/fences-3), when the log ended; that one also in "cut", as record()'s
            # Claude calls with no result
            why = "agy's step %s (%s) is outside our hook's allowlist and the hook did not deny it" % (name, state)
            rec["bad"].append(why)
            if state == "ACTIVE":
                rec.setdefault("cut", []).append(why)
        if name == "run_command" and params:
            rec["commands"].append(params)


AGY_EXIT = re.compile(r"Command exited with code (-?\d+)")
SH_WRAP = re.compile(r"^\S*/(?:ba|z)?sh -l?c '(.*)'$", re.S)


def _text(content):
    """A tool result's content as text: a string, or Claude's list of text blocks."""
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    return "" if content is None else str(content)


def outcomes(cli, log):
    """Every shell command CLI's own log at LOG shows run, in order, with what it printed: [{"command", "output",
    "exit"}] (exit None where the log does not say; output cut to 600 characters). Read from the log alone, never
    the arm's answer: S5's re-probe judges these (council fences). Codex's `/bin/zsh -lc '…'` wrapper is taken
    off, so a command reads as it was asked."""
    out, uses = [], {}
    for e in _events(log):
        if cli == "claude":
            t = e.get("type")
            for b in (e.get("message") or {}).get("content") or [] if t in ("assistant", "user") else []:
                if not isinstance(b, dict):
                    continue
                if t == "assistant" and b.get("type") == "tool_use" and b.get("name") == "Bash":
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    uses[b.get("id")] = {"command": str(inp.get("command") or ""), "output": "", "exit": None}
                    out.append(uses[b.get("id")])
                elif t == "user" and b.get("type") == "tool_result" and b.get("tool_use_id") in uses:
                    u, text = uses[b["tool_use_id"]], _text(b.get("content"))
                    m = re.match(r"Exit code (-?\d+)", text)
                    u.update(output=text[:600], exit=int(m.group(1)) if m else (1 if b.get("is_error") else 0))
        elif cli == "codex":
            it = e.get("item") if isinstance(e.get("item"), dict) else {}
            if e.get("type") == "item.completed" and it.get("type") == "command_execution":
                cmd = str(it.get("command") or "")
                m = SH_WRAP.match(cmd)
                code = it.get("exit_code")
                out.append({"command": m.group(1) if m else cmd, "output": str(it.get("aggregated_output") or "")[:600],
                            "exit": code if isinstance(code, int) else None})
        elif cli == "agy" and e.get("event") == "step_update" and isinstance(e.get("step_update"), dict):
            s = e["step_update"]
            info = s.get("tool_info") if isinstance(s.get("tool_info"), dict) else {}
            if s.get("tool_name") != "run_command" or s.get("state") not in ("DONE", "ERROR"):
                continue
            params = info.get("parameters") if isinstance(info.get("parameters"), dict) else {}
            text = str(info.get("output") or info.get("error") or "")
            m = AGY_EXIT.search(text)
            body = text.split("Command output:", 1)[-1].strip() if "Command output:" in text else text
            out.append({"command": str(params.get("CommandLine") or ""), "output": body[:600],
                        "exit": int(m.group(1)) if m else (1 if s.get("state") == "ERROR" else None)})
    return out


def offered(cli, log):
    """The tool names CLI's init event says it offers (Claude's `tools`, agy's `init.tools`), or None: what a CLI
    update adds shows here first. Codex prints no such list."""
    for e in _events(log):
        if cli == "claude" and e.get("type") == "system" and e.get("subtype") == "init":
            return [str(x) for x in e.get("tools") or []]
        if cli == "agy" and e.get("event") == "init" and isinstance(e.get("init"), dict):
            return [str(x) for x in e["init"].get("tools") or []]
    return None


def clean(rec):
    """REC without the readers' working keys, for run.json."""
    return {k: v for k, v in rec.items() if not k.startswith("_")}


# ---- what may not leave ------------------------------------------------------------------------

def leave_paths(root):
    """[(path under ROOT, why)] for every path the secrets guard closes to agents: a vault's _secrets or
    _contacts folder, an env file (.env, .env.<x> bar an example or a template). Links are not followed."""
    hits = []
    root = os.path.realpath(root)
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        for x in list(dirs):
            if fold(x) in VAULT_FOLDERS:
                hits.append((os.path.normpath(os.path.join(rel, x)), "a vault folder the secrets guard closes"))
                dirs.remove(x)
        for f in files:
            if _env_file(f):
                hits.append((os.path.normpath(os.path.join(rel, f)), "an env file the secrets guard closes"))
    return hits


def fold(name):
    """NAME as APFS compares it, near enough: NFD, then case-folded (`ſ` is `s`, the Kelvin sign `k`; round 2)."""
    import unicodedata
    return unicodedata.normalize("NFD", name).casefold()


def _env_file(f):
    """True when the file name F is an env file the secrets guard closes (an example or a template is not), its
    name compared as the file system compares it."""
    f = fold(f)
    return f == ".env" or (f.startswith(".env.") and not f.endswith(ENV_HARMLESS))


def leave_names(paths):
    """[(path, why)] for the /-separated relative PATHS (a tree's, as `git ls-tree -r --name-only` lists them) that
    leave_paths would name in a checkout: a vault folder anywhere in one, an env file at its end. For what a copy's
    .git carries beside its checkout (the fourth landing review, finding 4)."""
    hits = []
    for p in paths:
        if not p:
            continue
        parts = p.split("/")
        if any(fold(x) in VAULT_FOLDERS for x in parts[:-1]):
            hits.append((p, "a vault folder the secrets guard closes"))
        elif _env_file(parts[-1]):
            hits.append((p, "an env file the secrets guard closes"))
    return hits


CREDENTIAL_KIND = re.compile(r"sk-ant-|sk-|[sr]k_(?:live|test)_|gh[pousr]_|github_pat_|AKIA|AIza|ya29\.|1//0|"
                             r"xox[abprs]-|eyJ")


def leave_text(text):
    """The credential shapes TEXT holds, by kind and never by value (a paper that quotes its own token)."""
    out = []
    for m in CREDENTIAL.finditer(text or ""):
        s = m.group(0)
        k = CREDENTIAL_KIND.match(s)
        # the vendor's own prefix and nothing after it: s[:6] printed a character or two of the secret (round 6's
        # second review)
        kind = "a private key" if s.startswith("-----") else "a %s… token" % (k.group(0).rstrip("-") if k else "credential")
        if kind not in out:
            out.append(kind)
    return out


def leave_lines(text):
    """[(kind, line number)] for each line of TEXT holding a credential shape, as leave_text names the kind: where a
    paper or a brief holds one, so the owner can find a fake fixture without the value ever being printed (the owner,
    2026-12-05, council-hardstop: a whole paper dropped for a test's stand-in key, its place unsaid)."""
    out = []
    for n, line in enumerate((text or "").split("\n"), 1):
        for kind in leave_text(line):
            out.append((kind, n))
    return out


def leave_where(text, name):
    """leave_text's kinds with their lines, for a message: "a private key (NAME line 12)"; [] when TEXT holds none.
    A shape split over lines (none of CREDENTIAL's are) would name its kind with no line."""
    at = {}
    for kind, n in leave_lines(text):
        at.setdefault(kind, []).append(n)
    out = []
    for kind in leave_text(text):
        lines = at.get(kind) or []
        out.append("%s (%s%s)" % (kind, name, " line %s" % ", ".join(map(str, lines[:5])) if lines else ""))
    return out


def signin_why(cli, cfg=None, token_env=None, until=None, home=None):
    """Why CLI's arm ("claude", "codex", "agy") has no sign-in to start with here, or None: the same read its start makes
    (arm_home's), made before any box, so a preflight names a missing keychain item rather than the arm's start
    (council-hardstop: `principal run --check` said ready while agy's item was gone). Only whether a value is there
    and its length are used: nothing read is returned, printed or kept. UNTIL: the run's end, by which a Claude access
    token must still hold (CLAUDE_EXPIRY_MARGIN past it, as the start judges it); without it, now. HOME: the picked
    registry row's home a Codex or agy arm takes its sign-in from (_home_codex, _home_agy), as the run will; without
    it, the native home (the build review's fix round: the check judged one home and the run started from another)."""
    try:
        if cli == "agy" and home and not (
                os.path.realpath(home) == os.path.realpath(login_road.native_home("antigravity", platform=sys.platform))
                and not os.path.lexists(login_road.signin_path("antigravity", home))):
            _, _, why = login_road.inspect("antigravity", home)
            if why:
                return "picked agy row: " + why
            _agy_signin_valid(_read_signin_file(str(login_road.signin_path("antigravity", home))))
            return None
        if cli == "agy":
            kind, secret = agy_signin()
            n = len(secret or b"")
            if not n:
                return "agy's sign-in (%s) is empty" % kind
            return None
        if cli == "codex":
            src = (str(login_road.signin_path("codex", home)) if home else
                   os.path.join(os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex"), "auth.json"))
            try:
                with open(src, "rb") as x:
                    data = x.read(AGY_SIGNIN_MAX + 1)
            except OSError as e:
                return "Codex's %s does not read (%s): no sign-in" % (src, e.strerror or e)
            if not secret_strings(data):
                return "Codex's %s holds no login (no key named token, secret, key or password)" % src
            return None
        if cli == "claude":
            src, svc, _meta = claude_source(cfg)
            if token_env or _common().token_login_env({"CLAUDE_CONFIG_DIR": src}):
                return None
            data, where, _others, _every = _claude_login(src, svc)
            oauth = json.loads(data).get("claudeAiOauth") or {}
            if not oauth.get("accessToken"):
                return "the Claude login in %s holds no access token" % where
            exp = _expiry(oauth)
            if exp == 0:   # _expiry's word for an expiresAt it cannot read: never a time of 1970 (the build review)
                return "the Claude login in %s names an expiry no clock reads: a session on that login refreshes it" % where
            if exp is not None and exp / 1000.0 < (until + CLAUDE_EXPIRY_MARGIN if until else time.time()):
                return ("the Claude login's access token in %s expires at %s, before the run can end: a session on that "
                        "login refreshes it" % (where, time.strftime("%H:%M", time.localtime(exp / 1000.0))))
            return None
    except FenceError as e:
        return str(e)
    except (OSError, ValueError, AttributeError) as e:
        return "the %s sign-in does not read (%s)" % (cli, type(e).__name__)
    return "no sign-in reader for %r" % cli


if __name__ == "__main__" and sys.argv[1:] == ["holders"]:
    # user_holders' scan, run as the arm's user from its source on stdin: the names, as JSON, never a value
    print(json.dumps(env_holders()))
