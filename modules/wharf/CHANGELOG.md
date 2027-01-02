# Changelog — wharf

## Unreleased

- The checkpoint reads what an `echo` or a `printf` prints into a local shell's pipe (`printf 'ls\nreboot\n' | bash`), after
  every script that is typed out. Where shells print one `echo` apart, each text is judged; a `printf` form that is not read
  is left out alone, and past 100,000 characters printed so is every later `printf` (guard gaps S10).

- zero-limits-split S6: add read-only `wharf/linux-runner-slots` resolver (`lib/runner_add.py`: `resolve_slots`,
  `parse_slots_text`, `read_local_runner_mapping`, `SlotsResolution`, `SlotsEntry`, `SlotsError`) and
  `ci-provider --runner slots <alias>` (runs before repository lookup without git, SSH or GitHub; reads live and base
  layers directly across this host's normalized fleet name and `wharf/ci-runner-local`, returns `0` for pauses and `1`
  when absent, retains the winning entry and first matching base entry without mutating files, and refuses malformed
  counts, unreadable files or ambiguous local mappings for the names they concern). Existing `linux_slots` callers and
  `modules/wharf/limits` stay unchanged until S7/S8.

- The checkpoint reads local scripts from shell arguments, literal `eval`, here-documents and here-strings, including a
  bare `cat` pipe. Original offers keep budget priority; failed scripts leave valid siblings readable, and later ambiguous
  Bash help/version flags retain stdin candidates while ordered noexec options suppress new script offers (guard gaps S9).

- `/finish` unattended: where the scope's tug takes the head, a clean review ends the session and no one waits for CI (`unattended.md`'s
  step 11 part; queue-root-cause S48). `autofinish-run lander linger` prints 0 until the tug is released, which skips the part.

- `scopes check` reports duplicate folder spellings with fixed words without claiming granted pages are held, prints every fault a key has,
  tolerates `samefile`'s malformed-path errors, and covers misplaced subfolder entries across both checkout trees
  and a removed worktree still listed by git (repo-sheep-team S1 follow-up).

- `todo-md lint` skips the quoted note in an idea's seed (`bl-idea-v1-…` briefs and blueprints) as it does a bug's quoted
  issue, so an idea that quotes a TODO id leaves its home's check green (idea-start S8).

- The checkpoint's page note keeps keel's recovery command whole on a page that is up too, where a hold met while its
  Approve button was renewed was cut at 240 characters (`_names_recovery`, keel-deploy-saves S16).

- `tend --mirror --receivers` names every peer berth as `lane unavailable — not sent to` when the lane lookup
  times out or fails, alongside its failure reason and local-host verdict.

- mirror-push-split S27: the transcript mirror's fence holds a session for what it opened, not for what it named.
  `lib/mirror_send.py` (`opened`) withdraws one whose tool call's input or attached file's own name holds a confidential
  path, reason `opened` (was `text path`); the same path in a person's or the model's words, a title, a tool's answer or a
  listing no longer does. A line that does not read holds its session and is not searched. `PathFence.hit_line` is gone.
- mirror-push-split S26: `tend --mirror` beside `wharf/transcript-mirror-to` sends. `lib/mirror_push.py` takes one judged
  stage to each receiver in turn over `ssh`: it asks the far side its name, sends with `rsync`, and stamps `<host>.at` only
  after a whole transfer. A receiver that fails is named and holds up no other. `--dry-run` prints the calls.

- mirror-push-split S25: `tend` prunes the transcripts other hosts pushed here beside `wharf/transcript-mirror-to` too
  (`mirror_prune`), before the send and whatever that key holds, leaves a folder with this host's own name whole, looks nothing
  up under the network root (`_push_fence`), and ages out a killed `rsync`'s temporary file. `install.sh --schedule` takes any berth, a host with no pull list included, and
  a refusal names both reasons.

- mirror-push-split S22 (D3-A): `lib/mirror_send.py` (`passed_over`) cuts `auto_mode_rules` attachments and
  `api-request*` rows unjudged by the text path fence and keeps them off the stage even when they carry a `cwd`,
  while still judging their `cwd`s as any other; a cleanly decoded session left with zero kept `cwd` lines now
  withdraws with `"no kept cwd"` (leaving zero stage files).
- `scopes check` and `scopes write --from` diagnose `sheep.repo_teams` and unknown `sheep` fields via `common.sheep_repo_problems`
  with fixed field diagnostics that keep foreign paths and raw values out of output; `check` also names a key whose folder is no repository of its own (repo-sheep-team S1).
- mirror-push-split S24 (2026-12-29): `tend`'s `mirror_to()` now parses one destination per line
  (`[berth=][user@]ssh_host:<path>` ending in `wharf/transcripts`, stripping a leading `~/` once, refusing `~` / `~user`,
  skipping this host without a word, failing the run on a bad line or duplicate label without stopping other lines, and
  failing closed on an unreadable/dangling/empty/note-first file); `tend --mirror --receivers` judges open berths
  (`common.open_berths`), `dispatch host --json` lanes (`on`, `off`/`off:<host>`/`retired`, `offline` cached copy,
  failing closed on `held`/`bad`/unlisted/`unreadable`/no-answer) and the push list without sending, printing each peer
  berth, any refused line, and `this host: a berth` / `this host: no berth` (left out, the run failed, where unreadable
  node config hides it).

- Retired the landed-worktree VS Code lock indicator (the owner, 2026-12-28): removed `hooks/folder_locks.py`,
  `branches.worktree_states`, session-start indicator spawning and folder-settings copying in `hooks/sync.py`, and
  `OWNED_ELSEWHERE` (`git.branchProtection`) in `bin/scopes`, whose `write` keeps the owner's own entries there and drops the
  icon's. `sync.py --indicator off [<repo>]` stays as a one-time cleanup, under the lock the indicator held: it removes the
  hook's `git.branchProtection` entries (keeping owner entries and other settings), deletes a `.vscode/settings.json` the
  hook wrote once it is empty, takes the hook's line out of `info/exclude` where it hides no file in any worktree, names any copy
  of the owner's settings in the git dir, and removes `<git dir>/claude/worktree-states`. D3 (`remove_unpushed`, 7-day
  idle cleanup of never-pushed merged worktrees) stays unchanged.
- queue-root-cause S45 (2026-12-28): `pr restack` and `pr stuck` accept repeatable `--skip N[,N...]` and, on
  tug-configured scopes, verify and acquire queue CAS exclusion (`tugland.incumbent_take` / `incumbent_drop`) before
  restacking, rerunning or arming an unarmed green PR, skipping affected writes on an unread store and never flagging a
  tug-held `lander-hold` as an orphan (`tests/test_restack.sh`, `tests/test_stuck.sh`).
- suite-job-guard (2026-12-28): `tests/check.sh` runs under the shared launcher sentinel in `modules/regatta/tests/lib/suite.sh`, and
  `tests/test_ci_provider.sh` covers `.github/ci/share.sh`'s CI-road sentinel refusal on `linux` and `macos` shares.
- `scopes set SCOPE --shared-builders none` keeps every builder, Claude included, off shared nodes for a confidential scope;
  `--no-shared-builders` removes the key. `scopes check` names a value it does not know, and an installed core too old to
  judge the key refuses only where the key is set (builders-by-scope, 2026-12-29).
- pr-rerun-close S8 (2026-12-29): `pr close` and verified landings (`pr merge`, `pr carried --launched-via M`) add proof
  P3 (`lib/pr_close.py`) to close an open pull request redone from its base once the merged redo lands, without deleting
  any branch. P3 requires a whole `Redo of #N at <head sha>` line (LF or CRLF) in the merged redo's body or commits or
  under the `Status:` line of a design doc on `origin/<base>` it belongs to, zero open steps in that plan (and any plan
  the landing touched) with at least one `done` step parsed by keel, no open step of any live plan on `origin/<base>`
  naming `#N` or its branch, `#N`'s head unchanged since the line was written, and every `pr close` safety guard;
  anything unread keeps `#N` open and says why. `Supersedes #N` keeps P2 and its ancestry unchanged.
- `ci-provider` and `runner-daemon` pin GitHub Actions runner v2.339.1 for Linux and macOS installs.
- runner-image-shrink (2026-12-28): a Linux runner's image builds from clean with a peak of about 1.8 GB beside the image in
  use, not 5 GB, so a CI VM with a 10 GB disk can take its weekly build without cache. The Containerfile is a chain of stages,
  each built by a `podman build` of its own; the runner is unpacked in five layers; the tarball, the seed and the lockfiles
  are bound, never copied, which leaves the image 284 MB smaller with the same files. A build that fails or is cut gives
  back its build containers, temp and layers, and the runner keeps the image it has. The room check wants that build's own
  peak, read off the image in use, and `CI_REBUILD_RESERVE_MB`; `--runner install` builds through the same script.
- The checkpoint hook reads a Bash command a second time, by `hooks/shell_reader.py`, and judges a command after `|&`, one behind a
  wrapper's valued option (`timeout -k 5 60`, `flock -w 5 FILE`, `ionice -c 2`) and one after a `cd`, in that folder and the
  session's, as it judges any other. It only adds a refusal; a form the reader does not model, or a fault in it, leaves the verdict as
  it was. A command past a size the hook reads in time (200,000 characters, 20,000 outside here-documents, 1,000 separators:
  `shell_reader.BOUND`) is refused unread in both modes, by the size it is over. A word too long to be a path is judged by its
  text instead of failing the whole check (hook-guard-gaps-redo S2; `tests/test_live_offers.py`).
- The gh gate has a remote-only mode, for a turn whose run record says so (vendor-github-parity-redo S6): the real gh runs
  in an empty folder under the login's state, with the registry's repository in `GH_REPO` and `gate/no-git/git`, which
  answers nothing, first on its PATH. A selector-free `gh pr view` gets the run's branch, `gh pr create` its `--head`,
  `gh release create` `--verify-tag` where no `--target` is given (a tag GitHub lacks then needs one, and the refusal says
  so). A file gh only reads (`--body-file`, `--input`, `-F key=@file`, a release's asset) is read by the gate, under the
  run's folder alone, through no link, and handed over as a copy (up to 16 MB, an asset 2 GiB); no verb or flag that touches this host's checkout or files
  passes otherwise. Where the request never left for want of a network the refusal names the way out of the sandbox; a
  request cut off on its way (EOF, a reset, a timeout) keeps gh's words alone, since GitHub may have done it.
  A call whose turn carries `REGATTA_GH_REMOTE_ONLY` and whose run record is not found is refused, never run in the turn's folder.
- The checkpoint hook refuses a file tool's write into `.git` in any case of its letters: a Mac's disk opens `.GIT` too.
- Checkpoint now checks and claims worktree ownership under the same lock as restart recovery.

- `pr stuck --json` adds `main_red` to completed red rows: main's newest judged `check.yml` red, a verified
  green on its tip or before a tip landed by a merged PR into the base, or `null` for unread or unverified
  evidence. Branch and scheduled runs share one verdict per repository/base per pass; pending rows stay pending.
- Checkpoint preserves full Keel pull and Helm backlog recovery commands in mirror warnings; ordinary errors retain
  the 120-character bound, including a regression for a quoted 153-character command (keel-deploy-saves S14).

- The checkpoint hook denies `gh pr close` and `gh pr merge` with `-d` or `--delete-branch`, which delete the pull request's
  branch, where the command's words show the call; `--delete-branch=false` and a call without the flag pass. The gh gate's
  table refuses both flags for every caller, attended or not (pr-rerun-close S7).
- The checkpoint hook's quote-aware reader ends a command at an operator with a redirect tight against it (`;>log`, `&2>log`), and reads
  `\$` in a double-quoted `bash -c "…"` or `eval "…"` as the shell does. The denies that share it (`gh pr create` by its raw
  form, a merge in another team's repo) follow.
- pr-rerun-close S5 (2026-12-28): a branch whose changed file has a name git reads as a pattern (`:a.md`), that holds
  a carriage return or, on a Mac, a decomposed accent no longer counts as landed while main lacks that file, nor one that
  undid a change where it and main have two merge bases. The session start's archive and helm's cards ask the same proof. The reaping rules' merge check
  also names a submodule that a `.gitmodules` with `ignore = all` hides.
- `runner-daemon` gives each Mac runner a security session of its own (`SessionCreate` in its LaunchDaemon). Without it the jobs
  ran in the system's session, where macOS never looks in the login's keychains or a moved HOME's, so a suite's stand-in keychain
  read as empty. A runner found without it is repaired and restarted between two jobs; `--check` names it.
- The gh gate refuses every write of a run whose record says `gh_reads` (`dispatch --gh-reads`), reads as before.
- `/finish <branch>` reads and reports `pickup open`'s `⚠ named by <branch> (<file>:<line>)` and goes on; every other ⚠
  still stops it (pickup-named-by-redo S3, `skills/finish/other-branch.md`). It reads `pickup show` first for a
  launched branch, which `open --here` does not refuse, though the skill said it did.
- `review-gate plan` and `merge` take `--as DIR` (early-redesign S22): where `--repo` is a copy of the build in DIR, DIR's brief,
  project and primary checkout decide the principal rule, the launcher's gates and the project's tiers. The log line keeps the copy's name.
- mirror-push-split S4 landing fixes: a hangup or Ctrl-C removes `tend --mirror --dry-run`'s stage as SIGTERM does, a signal during
  the removal waits for it, and the next dry-run sweeps one a SIGKILL left; a folder whose name the core's `mirror_fence` takes is
  fenced whatever its lines' cwd, with no lookup on the network root (`openplace.Snapshot` carries `reg`); `lines: cut=` counts sent sessions alone; a staging failure names no session id or folder.
- mirror-push-split S4 review fixes: staging uses the screened log directory as its explicit temp parent, avoiding
  unchecked temp probes; prefix factoring stops at 32 levels and flattens deeper alternatives in longest-first order.
- mirror-push-split S4: `tend` judges each unfenced session file once with `mirror_send.judge` and reports post-fence
  send share, lines cut, bytes after cuts and withdrawal reasons. Push `--dry-run` locks without waiting, lowers
  priority, stages `0700`/`0600` copies with source mtime kept, removes held/withdrawn multi-copy ids, and cleans up
  its temp folder; `--counts` never stages or locks. Login/stage collisions refuse before session reads. D2-C keeps
  guarded lines without word checks. The text fence factors shared literal prefixes and drops covered path descendants.
- queue-root-cause S46 (2026-12-31): `pr`'s `restack_one` and `checks_settled` accept optional `contexts=None`, and
  `pr restack <N> --landing-contexts` passes the required checks GitHub itself names for a single PR (refused with
  `--all`; "not now" when neither live read names any) so the tug can supply its landing's contexts while `pr restack --all` keeps today's read unchanged (`tests/test_restack.sh`).
- `sync.py`'s config on move also runs the overlay's `--config` when lighthouse's installer (`libexec/overlay`) changes: its
  hash joins the `regatta/.config-at` stamp. An installer edited in the core, a core's primary off its main branch, or git not answering there,
  holds the run and is said once, from a record of its own (`regatta/.config-run.held`) that ends with the hold. Each host runs `--config` once at the first start after this.
- twin-green (2026-12-27): `openplace` reads git 2.56's new words for a `.git` file whose folder is gone ("gitfile does not
  point to a valid repository") as it reads the older ones: no repository there, never an unreadable one. Its `tend
  --schedule` cases skip where wharf-runs' `clock` is absent, and the machine-push case keeps out a system git config
  that trusts every folder.
- The checkpoint hook's second reading offers each file-writing redirect as `> target` (or `>> target`), as typed and
  against the folder a literal `cd` or `pushd` entered (`hooks/shell_reader.py`, `hooks/checkpoint.py`): a repo's live
  pattern counts only where its match starts at the `>`, skipping inputs, `/dev/null` and its sibling devices, unquoted
  descriptor copies after `>&`, and process-substitution targets (`> >(x)`). Unquoted brace lists in redirect targets are
  expanded up to a cap, and a quoted `~` after `>&` is offered both expanded (bash up to 5.2) and literal. After `cd -`,
  `popd`, bare `cd` or `cd "$X"`, redirects are judged as typed until an absolute `cd`, and a `cd` inside a pipe stage or
  a list ended by `&` moves no later command. A `cd` option other than `-L` leaves the redirect folder unknown, `pushd -n`
  keeps it, and `..` in a target is never collapsed. Substitutions in an unquoted here-document's body are read in the opener's
  folder, `<<-` tabs stripped first. A brace range with a zero step, a padded negative endpoint or over the cap is left out, its line's other offers kept.
  What runs because a `cd` failed (`cd x || …`, the `else` of `if cd x`) is judged in the folder before it.
  Commands keep first use of the judgment cap (hook-guard-gaps-redo S4; `tests/test_shell_reader.py`, `tests/test_live_offers.py`).
- twin-last-three (2026-12-29): the gh gate reads git 2.56's words for a `.git` file whose folder is gone as it reads the
  older ones, so with that git `gh repo clone OWNER/NAME` runs in such a folder again. Under a confidential fence it is
  refused there as before.
- `review-gate`: listing a brand-new file in `.helloworld/allowlist.txt` no longer forces the top review tier
  (ev26-allowlist-floor). Where a diff only adds lines to that list and each names a file new in the same diff (no rename or
  copy git detects of a file the base has), the list leaves the floor set: it stays gated, with both readers and the same one-round cap,
  and takes its size tier's effort. A removed line, a file the base has, `exemptions.txt`, a diff that does not read or any
  other floor path beside it keeps the top tier.
- `todo-md stale [<repo>] [--days N]` prints a `TODO.md`'s item count against its cap of 10, each item first dated more than
  30 days ago (oldest first) and how many carry no date. `todo-md lint --base <ref>` prints one `NOTE` line, and fails
  nothing, when a branch grows a list over the cap; the core's suite shows it in a PR's check log.
- A repo of another team (`"merge": "theirs"` on its `repos.json` entry) is never merged from here (ev26-guest-merge,
  2026-12-28). `pr merge` refuses in every form before any write, also where the registry does not parse. checkpoint denies a
  raw `gh pr merge` and `gh api …/pulls/<n>/merge` or `…/merges` there, attended or not. `pr ready --hold` puts
  no `hold` label on its PRs, `pr restack` leaves them alone, a first push whose draft GitHub refuses opens none, and `pr ready` refuses where the base holds our automerge workflow. `pr ready` and `reviewed gh pr create|ready` refuse a branch that adds a file under
  `docs/blueprints/` or `docs/handoff/`, `.github/ci/line`, or a line with a `/Users/<name>/projects/` path, and name the files.
- checkpoint names `reviewed` (attended-review-split S6): in an attended session a raw `gh pr create` or `gh pr ready` is refused,
  in every repo, with the verb's whole path and `/finish` for our own workflow repos. A draft, `--dry-run`, `--help`, a text
  that names the form and an unattended run pass; anything it cannot judge passes too. `wharf/publish-redirect off` turns it
  off on a host. The push refusal, `ci-provider` and the pre-push template name the same two roads.
- ci-provider's pick ages a rerun of `check.yml` from its own start, never its first attempt's: a landing check is a rerun of a
  round's run, and looked like a stuck lane (`tests/test_ci_provider.sh`).
- names-open S19 (2026-12-27): switched action refusal callers (`bin/github-repo`, `lib/openplace.py`) to
  `common.repo_action_guard`; removed display name guards and host-segment masking from `bin/repos` (listing full
  registered names and full idle/parked branches even without a repo label), `bin/agy-handoff` (using the clone's
  key in refusal messages), and `bin/scopes` `write --from` (dropping guarded-member/label/unreadable-guard filters
  while keeping outside file, glob, descendant, raw-value and node protections, and emitting a fixed fault with known
  identities on geometry failure); updated `bin/scopes check` untied-address diagnostic to state the consequence for
  guarded operations. On a registry that does not read, `repos --branches` says a repo was not judged, on its count, missing
  checkout and failed fetch lines alike, never that it is a confidential scope's. A core without `repo_action_guard` is
  refused in words, `tend --mirror --counts` included.

- Vendor GitHub parity S7 review fix: unsandboxed Codex and Antigravity passes select read-only checks through the shared GitHub policy, retaining the start fence and current remote checks. Ungated builds still refuse GitHub calls; pass writes, path-qualified calls and compound commands remain refused. Under a confidential fence a pass is held to the gate's own word rules (no search, `--org`, blank filter or repository with no owner), and `{owner}/{repo}` is filled from the checkout.
- Vendor GitHub parity S7: retire checkpoint's read-only words road now that vendor launchers supply the gate; keep plain()'s shell differential and the gate's denial cases.

- third-reader-redo S1 (2026-12-26, docs/third-reader-redo-2026-12-26.md): `review-gate`'s `parse_code_review(strict=True)`
  requires valid UTF-8 non-empty string `file` (no NUL) and `summary`/`failure_scenario`, catches
  `OverflowError`/`TypeError`/`AttributeError`/`RecursionError`, accepts `[]` and `NO_FINDINGS` (with optional unique
  outside-repository notes only) as 0 findings, and rejects trailing text or `INCOMPLETE` declarations outside a fenced
  JSON block. `review-gate merge --third-reader` runs strictly in `--phase build` (ignored outside build), validates
  `commit == HEAD`, merges `[third-reader]` candidates into `items` and `readers` (zero-finding valid turns still set
  `ran: True`), and records `off-format`/`stale`/`unreadable` (`ran: False`) on faults while preserving the two Claude
  readers' merge (`tests/test_review_gate.sh`).
- git-256-wording (2026-12-29): the checkpoint hook reads git 2.56's words for a `.git` file whose folder is gone as it reads the
  older ones, so a vendor run's plain `gh` read passes there under a confidential fence, as with an older git. Any other git
  error is still refused. The merge drivers' check never read git's wording; a case now holds that.
- mirror-push-split S3 (2026-12-26): the new `lib/mirror_send.py` moves `tend`'s `_text_fence` into the shared library
  (`text_fence`, returning `places` too), compiles Candidate 3's folded path and longest-slug fence (`build_fence`, no
  regex globs), and adds the single-read `judge()` (`O_NOFOLLOW`, trailing partial lines skipped, only non-empty-`cwd`
  and `forked-from` lines staged byte for byte with U+2028 intact, `0700`/`0600` modes and source `mtime` preserved on
  `send` only, `withdraw > hold > send`, no word check or `guarded` cuts under D2-C). Nothing leaves a host yet; `tend`
  calls `mirror_send.text_fence` and S4 wires `judge()`.
- `runner-daemon` and `ci-provider --runner check` look for `gh` on a Mac runner's jobs' PATH, and name it when it is missing
  or does not run: a runner without it fails every automerge job that calls it.
- `wharf/transcript-senders` (evolve-any-node-build S8, 2026-12-29): the hosts the owner types on, whose transcripts aurora's `evolve`
  waits for.
- `ci-provider --runner install` takes the tag off a machine image's baked cache (`localhost/yard-ci-cache`) once the runner's
  image is built over it, so the next prune frees what the two do not share (vm-pipeline S8, 2026-12-28).
- A build round's Linux check runs the scripts whose own tools the patch touches, plus the core's (ci-fewer-tests,
  2026-12-29); the check a merge needs runs every script, as before. `tests/test_tiers.py` holds the planner, its map and the
  trigger's and gather's roads; `tests/test_round.py` that a green which left scripts out carries only to a round that would
  leave out the same.
- vendor-github-parity-redo S4 (2026-12-26): Claude's road is on. New `gate/git-credential` drops `GH_TOKEN=gh-gate`
  and runs the next `gh auth git-credential` found by the shell alone (`NoGate.test_git_keeps_the_host_login`,
  `NoGate.test_git_push_keeps_the_host_login`).
  `hooks/run_gh.py`'s `claude_rules()` now reads `gh_policy` directly (`UNATTENDED`, `ALWAYS`, `UNATTENDED_FLAGS`,
  `ALWAYS_FLAGS`, `repo sync`, `WIDE` under a fence, built-in aliases from `gh_reference.tsv`, exact + `-*` for `codespace
  ports` so `codespace ports visibility` stays open, flag-before-verb including `gh org -*`, plus GraphQL mutations,
  REST `pulls/*/merge` and `pulls/*/update-branch`, `--web` and every fence row), dropping rows for writes D1 B opened
  and failing closed to `Bash(gh:*)` if the table will not read. `hooks/checkpoint.py`'s `vendor_denied()` passes bare
  `gh` through to the gate when `common.GH_GATE_FIRST` is true in a text `gate_text()` finds whole:
  one plain gh command, its quoted words over several lines too, or lines with closed quotes and no heredoc,
  substitution, comment or shell's name as a word; any other text holding a gh, a path to gh and `pr merge|ready` refuse as before.
  It keeps main's words road otherwise; `owner_ask()` refuses
  `permission_mode == "bypassPermissions"` until probed on a live CLI. `hooks/run_gh.py` also provides the shared
  `git-cred-env` / `git_cred_overrides()` helper used by `dispatch` and lighthouse's `tool_path.py` to preserve
  overlapping URL-scoped, parent-URL, sibling and trailing global git credential helpers, and a repository's own helper
  for another host; both callers leave the gate off where it raises `GitUnread`: a git that fails or is slow, a helper that runs gh
  another way (`gh auth token`), holds a line break, or has a secret in its own text. A gh only the helper's own path
  finds is handed to `gate/git-credential` as its first argument. Not covered: a repository's own helper for github.com is
  emptied with the host's, so git signs in there as the host's login.

- review-quality S5 (2026-12-26): adds the `wharf/review-readers` live limit (`# group: overhead`, `# builders: same`,
  default `pair`, or `<stage>.<vendor>=pair|reviewer|code-review` across `build|landing|attended` and
  `claude|codex|antigravity`), validated by `review-gate limit wharf/review-readers` and read by `review-gate plan`
  (which gains `--cli`) and `merge` (`dials`). Gated, judge, principal and unreadable diffs always keep the pair (R5),
  the small lane keeps the surviving reader when `reviewer` is dropped, and the docs lane its reviewer (a dropped
  code reviewer stays dropped there too). `finish_dials` also stamps
  `wharf-runs/landing-reviewer` when wharf-runs is installed (`tests/test_review_gate.sh`, `tests/test_floors.py`).
  A merge line keeps the vendor it was told (`cli`), so an attended loop a vendor's session runs is read as its own slot.
  The dial's reader, `--readers`' and the reviewer report's parser are in `lib/reader_slots.py`, so `review-gate` stays
  under 3,000 lines; a third blind reader's CLI never names whose review a line is.
- The launched-worktree lock shows in a second window too (sync-lock-target-move-redo S4): beside a repo's own window file,
  where no `.vscode/settings.json` stands and a lock is live, the indicator makes one, hidden from git by the same
  `info/exclude` line as in a repo with no window file. It is not made where git tracks or un-ignores the path, where `.vscode`
  is a link, or while the window's list holds an entry of yours; with no lock left it stays as `{}`.
- mirror-push-split S5 (2026-12-26): when `wharf/transcript-mirror-to` is absent, `tend` and `tend --mirror` prune each
  standing non-symlink `<host>` folder in `wharf/transcripts/` that no `wharf/transcript-mirror` line names (a pulled
  host keeps today's pull-only prune): removing `mirror_fence != "quote"` folders, regular non-symlink `.jsonl` files
  over 8 days old, and the project/archive subfolders that run emptied, while keeping `<host>/`, `<host>.at` and any
  folder found empty. Torn or
  overlay-missing registry, absent `mirror_fence`, a pull list with a bad line, or any link layer fails closed and deletes nothing (`WARN` in bare
  `tend`, exit 1 under `--mirror`), and `--dry-run` deletes nothing. A host named only in a note, or as this
  host's own name, is left whole with a WARN.
- `reviewed` (attended-review-split S5): an attended session's way to open or ready a pull request outside our workflow
  repos. It runs `gh pr create` or `gh pr ready` only when a review loop ended clean on the commit the pull request will
  have, onto origin's own main, with the body from a file or the commits; `reviewed --check` gives the verdict alone. Each
  call that ran is logged with its commit and a hash of its text. With no wharf-runs it says that no loop exists and runs gh.
- vendor-github-parity-redo S5 (2026-12-26): `gate/gh-owner`, still on no PATH, runs one gh command with the owner's own login. In an attended
  Claude session checkpoint answers `ask` for a text that is one plain `gh-owner` command and writes a single-use mark into it
  (`hooks/owner_mark.py`); without that mark, for any other spelling, in a run nobody watches, in a vendor's session and where the host's gh is the
  machine account's it runs nothing. The
  gate's table and fence hold as for `gh`.
- pr-rerun-close S6 (2026-12-29): `pr close <N> --superseded-by M` also closes a pull request whose files read otherwise
  on its base, where merged #M says `Supersedes #N` (or Replaces, Closes) on a line of its own and took its head. A verified
  landing (`pr merge`, `pr carried --launched-via`) closes what it says it supersedes the same way, with or without a
  carry, and prints a `Supersedes:` line for each.
- pr-rerun-close S5 (2026-12-28): `pr close <N> --reason TEXT [--dry-run]` closes an open `claude/*` pull request whose
  work is on its base, with TEXT as the closing comment. A live lock, dirt or unpushed work in a worktree here refuses it.
  Exit 0 closed, 3 refused, 2 not now. No branch or worktree is deleted.
- `review-gate` lets Jev decide confident pairs again: `jev-1.14.0`, the version `jev-latest` has answered as since
  2026-10-22, joins `TAKES` on its re-measurement (35,169 pairs beside Opus, 54.4% confident, 0.12% disagreements). A
  version outside `TAKES` stays shadow, and a merge now says so once on stderr, naming it.
- `github-repo` creates a new repository as the registry's `machine_account` where this host holds its login: private,
  the owner invited as admin and the transfer to them started, registered at the owner's name. The transfer lapses
  after a day: run again, it starts it again, or points origin at the owner's name once accepted. A name the owner has already, as either
  login on this host sees it, is refused before anything is created. `--as-owner` keeps the old road (the owner's own login creates and the machine account is invited), as does a host with no
  machine login; an unattended run is refused both, and `--owner ORG` too unless it is attended. A repository with Git LFS files
  takes `--as-owner`: the machine's push runs no hook.
  The confidential fence on `gh` and git covers such a repository under the machine account's name too, where it stands until the transfer.
- `agy-handoff bind [--check | --remove]` (agy-kit S13, 2026-12-26) gives an Antigravity window its own `/finish`, `/todo` and `/keel`, from
  `templates/agy/skills/` here and in keel. `/finish` there ends with the hand-over: a push of that branch alone under an explicit
  lease, the receipt, the line to paste. A defect noted there lives in the receipt alone. Installing and removing are a
  person's; a skill of the person's own, a link and an unreadable file are left as they are.
- vendor-github-parity-redo S12 (2026-12-26): the gh gate, still dormant, knows the run's own pull request. In a run nobody
  watches it is one whose head is a branch the run record pairs with the run's repository, or the branch checked out
  where gh is called; a write to it refuses, a sibling's runs, and `pr create` is a draft in the run's own repository
  alone. GitHub is asked only where the verdict hangs on it (the repository's present name, each branch's pull requests,
  the present name of another repository the write names, so a former name of the own counts as it), and no answer
  refuses. A record with no pair, or with two repositories, keeps the refusal of every such write. `gh_policy`'s verdict
  names the repositories an unattended write reaches (`reached`).
- `scopes` takes a path through a symlink loop as an outside scope's glob would, on Python 3.13 and newer too, where such
  a path resolves without an error.
- `/finish --handoff BRANCH TIP` (agy-kit S12, 2026-12-25) takes the line `agy-handoff make` prints: `skills/finish/handoff.md`
  proves it, opens the branch at that commit (wharf-runs' `pickup open --exact-tip`), proves it again before the first write and
  lands it with every gate kept. The receipt's open items wait for the owner, its checks count for nothing, each rebuild starts
  at the merge base with origin's main as fetched, and the receipt commit falls away. `agy-handoff origin [--pushed COMMIT] FILE` is new:
  it prints the commit to lease a push on, or refuses a push that is not this landing's. The spine is trimmed to hold its bound.
- `ci-provider --runner fit` no longer stops a runner that has just been given a job. It judged a runner idle by "no
  `Runner.Worker`" alone, which is so for a second or more after the listener takes a job; its stop now asks the listener
  too, by the text lighthouse's `burst` drain runs (the core's `runner_claim`), and leaves up a runner whose listener
  wrote its log in the last minute or cannot be read, naming those it could not read. The keep-alive swap stops its idle
  runner before it starts the stale unit, so a kept runner never leaves the host one over. Exit codes and JSON as before.
- `/finish` skips its review on a clean attended loop, this session's own included, as on a build's (attended-review-split S3);
  the finish line's kept `audit` answer is asked again once such a loop ends, and a skip's log line says whether it stood on one
  (`attended`).
- The checkpoint hook's second reading takes in substitutions: each command inside a `$(…)`, a backtick pair, a `<(…)` or a `>(…)`, in
  double quotes, a `${x:-…}`, a `[[ … ]]` or a redirect too, is judged as it would be alone, in the folder its holder stood in and by its
  own `cd`, so an unattended ``echo `sudo reboot` `` is refused where a repo's live pattern names it. A program that is no plain reader
  and names a live file there is refused with it (`diff <(sort F) y`). It only adds a refusal; a here-document or a `case` inside one leaves
  the verdict as it was (hook-guard-gaps-redo S3; `tests/test_live_offers.py`).
- The session start's Drive note names the confidential repos whose folders are not verified limited, a guard-listed one as
  a count (names-open S15; lighthouse's `drive-limits note` judges the names, `hooks/sync.py` prints it).
- finish-evidence-redo S4 (2026-12-25): a tip `pr strays --accept-prepared` took on evidence another host's build left
  stays accepted once a review loop ends there and takes the mark off that receipt.
- mirror-push-split S2 (2026-12-25): `tend --mirror --counts` (always available) and push-key `tend --mirror --dry-run`
  (`wharf/transcript-mirror-to`) scan this host's 8-day Claude login windows through `lib/openplace.py` and print counts,
  the share, open-only share, bytes and timings without naming any session id or folder and without staging, sending or
  saving state. Present `wharf/transcript-mirror-to` selects the push road without reading `wharf/transcript-mirror`,
  refuses invalid/self keys and bare `tend --mirror` until Part 3 lands, and leaves bare `tend` tending repos without
  pushing.
- node-scratch-tidy-redo S7 (2026-12-25): the reviewers' shared body keeps scratch work in the session's scratch folder,
  never under a name of its own in the temp root, and has a reviewer remove its clones before its final message.
- `bin/agy-handoff` (agy-kit S4, 2026-12-25): a branch frozen in an Antigravity window is proven by its exact tip. The notes (repo,
  branch, main, base, checks, open items) travel in the last, empty commit as one `Agy-Handoff:` line; `make --message` prints that
  line, `make` proves the pushed branch and prints `/finish --handoff BRANCH TIP`, `check` and `check --here` prove it again in the
  registered clone, and `home` names that clone. Any other local tip, a dirty, busy, locked, held or damaged worktree, or a
  record that does not read stops it, and nothing is repaired.
  Cases in `tests/test_agy_handoff.py`, sync's 2 h and autofinish's 40 min windows among them.
- tend-commits-hidden S1 (2026-12-25): the session-start pass saves a dead session's work by what plain `git status` shows.
  Untracked files that `status.showUntrackedFiles=no` hides, and a submodule's new commit that `ignore = all` hides, are no
  longer committed or pushed, alone or beside an edit. They still keep the worktree, and a missed push is still retried.
  Each such commit is previewed in full first, small ones too: one git cannot preview is held with the reason, and staged
  renames whose new names are gone count as lost files. A secret the session took out of git no longer holds its work,
  unless a folder of the same name took its place. A save is refused, a plain edit's too, while a commit not on origin yet
  holds a secret its push would publish. A file name that is not UTF-8 no longer stops a checkpoint or the session-start
  message.
- `scopes check` fails on an address in a guard list (`regatta/guarded`, the registry's `guarded`), which fences no
  contents (bar a clone's under that very path, for `github.com/…` with no scheme) and may hide every repo name on the host. It gives the line's place, never its text, and asks for the registry
  key. A path that names no registry key is a note (names-open S14).
- mirror-push-split S1 (2026-12-25): the new `lib/openplace.py` says whether a folder is an open checkout, for the
  transcript mirror's push to come. Nothing calls it yet and nothing leaves a host.
- finish (landing-allow-rule, 2026-12-26): step 11 runs `pr ready` and `pr merge` each as its own command by full path, with no variable, `cd`, `;` or `&&` around it, a shape the launcher's allow rule matches.
- node-identity-redo S11 (2026-12-25): a tip `pr strays --accept-prepared` took stays accepted once `build-review checked`
  takes `intent_ref` off the same preparation.
- hook-guard-gaps-redo S1 (2026-12-25): `hooks/shell_reader.py`, a small reader of shell text with a closed grammar, for
  the checkpoint hook to ask beside its own reading from S2 on. `scan` gives the commands a shell would run, and raises
  `Unmodelled` for any form outside the grammar or past its caps (100,000 characters, 400 commands, 6 levels), and for any
  mention of zsh's `functions`, `commands` and the like where text is evaluated again, a plain read too. Nothing
  calls it yet, so no verdict moves. Cases: `tests/test_shell_reader.py`.
- ship-other-project-redo S3 (2026-12-24): a stopped landing's fix-round brief carries the build's `Steps:` and `Ship:` lines,
  and a return's `Built in:` and `Review:` lines, beside its `Tier:` line (`/finish`'s review loop).
- backlog-flow S3 (2026-12-24): `todo-md file` posts a `Seen again` on any open bug of its repo over a day old when the
  same finding is filed again, not only on a latent one. A live or held bug's clock in lighthouse's `ops bound` reads it;
  before, the second filing printed `filed already` and left no trace. A bug labelled `ops:failed` counts too, open or
  expired.
- vendor-nas-write-guard-redo S4 (2026-12-24): the checkpoint hook judges every path by the core's `nolookup.walk` and `land`, so one
  that reaches the NAS root (`lighthouse/nas`) by a link, by another spelling of the folder above it or by a `..` after a
  link is no longer looked up there, and a `PLANS_DIR` on the NAS is no longer looked up at every unattended write. A
  record folder there is found by either spelling of the root's parent. A path past a link loop that runs through the root is judged
  by the text left, never taken for the NAS; and `<checkout>/<loop>/../f` is refused from that checkout's own main too,
  where on Python 3.9, a Mac's own, the hook crashed and let it pass. On a core without the walk the hook does what it did. Limits:
  a checkout on the share is outside the workflow by a link too, as one typed is; a record folder is not known by the
  target of a root that is itself a link (the key must name the target); the check on an unattended run's commands still
  folds a `cd` by its text; and with a key set, `cd <dir>/<loop>/.. && git commit` is judged by the folder left on every
  Python, as it was on newer ones (on 3.9, by the session's checkout). `cd <link into the NAS>/../<dir> && git commit`
  is judged by the checkout beside the link, where the shell's `cd` lands, as long as the path ends under the root with its links
  followed: past a link to the root itself, or with more `..`, it is judged where the link leads, as past any other link (issue
  [cd-dotdot-link]). A folder missing on the NAS is not known to be: `cd <link>/<missing> && git …` is
  allowed, and fails by itself, but `cd <link>/<missing>; cd <a worktree another session holds> && python3 -c …` runs, and so does an
  unattended run's live script after `cd <link>/<missing>;`, as after a typed NAS path (issue [cd-into-nas-may-fail]); a path past a link loop whose text ends on the NAS or outside the checkout
  is judged there (no kernel opens it), and a Write through a link to a file, or to nothing, on the NAS is judged as on it; a path through the NAS root and out no longer proves an in-place record (`in_place`), since a link on
  the share is not followed, and nor does one past a link loop; and after a `cd` into the NAS, typed or by a link, whatever takes
  from a sibling worktree (`cp`, `git show … >`, `cherry-pick`, `merge`) counts as taken into the session's checkout until an absolute
  `cd`: refused on main, recorded as a carry elsewhere. So does one after a further relative `cd` into another worktree, which
  the hook judged by that worktree before. A relative word after that `cd` is read from the folders the shell may stand in, whether
  the `cd` worked or failed; a second absolute `cd` into the NAS keeps only the folder it stood in before the first, and an
  absolute one that fails elsewhere keeps none. A refusal in a checkout whose `.env` links to the NAS no longer looks there.
- attended-review-split S11 (2026-12-24): `review-gate plan` and `merge` take `--phase attended`, for the loop
  `build-review start` opens. It is routed as a build's, and a docs-only branch keeps its reviewer.
- attended-review-split S12 (2026-12-24): the finish skill sends an attended review loop's divergence hit to the user who
  is there, by `build-review start … --go-on`, and writes no D-item for it.
- keel-table-options S3 (2026-12-23): the finish skill's review loop asks for a choice's options as `- A — …` bullets,
  the trade-offs table under them.
- hook-quoted-split (2026-12-23): on main, the checkpoint hook denies `cd <worktree> && git rebase --exec "cd <primary> &&
  git commit" main`. It split the command at the quoted `&&` too, saw one git in each half and let the write through by
  the worktree's name. A command with an `&&` inside quotes and a git after it now needs the session's own checkout to
  allow it as well, and no denial is lost. From main a commit message holding `&& git …` is denied too, and the denial
  says how to go on: `git commit -F <file>`. Git's `--attr-source`, `--shallow-file` and `--config-env` with a separate
  argument no longer hide a write, a push or a `claude/*` deletion from the hook; an argument named like a git command
  or an option (`--attr-source commit`) is refused.
- `scopes border` (cr-s2-redo S8, 2026-12-24): what still leaves a confidential scope on this machine, as three counts
  with no name or path. Attention rows that keep the scope's words, over every month file; commands the fence refused on
  the way out (`out`) or let through unread (`out?`) in 7 days; and sessionpipe outbox files of 7 days that name the scope
  in more than status. An open scope's rows are never counted, nor is the outbox of a scope that publishes `all`. A row or
  a file whose folder is gone from outside the projects folder is said beside its count, since whose it was cannot be
  told. No registry, or one that does not read, is one line and exit 1; a log that does not is said as `not counted`,
  never as 0, and exits 1 too. No session start runs it: it asks git about each folder and reads the week's outbox, under
  a minute on a busy Mac. Cases: `tests/border_cases.py`.
- cr-s4-redo S6 (2026-12-24): beside the wall, each member's rules file sets `remoteControlAtStartup: false` and, in `env`,
  `DISABLE_ERROR_REPORTING`, `DISABLE_BUG_COMMAND` and `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, each `"1"`. One set otherwise is
  left, with a `⚠` that names the key. A wall that comes down takes back only the values that are its own. An `env` that is no
  object, or a `remoteControlAtStartup` that is neither true nor false, is a `✗`, as the CLI would drop the whole file. An open
  repo gets none of them. `crossSessionInbound` and `DISABLE_TELEMETRY` are left alone: the first makes the CLI drop hails,
  the second stops the feature flags a session started from another device needs.
- sync-lock-target-move-redo S2 (2026-12-24): each session start copies a git-ignored `.vscode/settings.json` that holds
  anything of the owner's to `<git dir>/claude/folder-settings.json` (mode 0600) before it may move main, since git
  replaces an ignored file unsaid once main tracks its path. The next attended start after those settings are gone from
  the file names the copy, once, and renames it to `folder-settings.told.json`. Settings it takes the place of stay
  beside it as `folder-settings.earlier-<hash>.json`, the newest five. A copy that fails is a `⚠` line.
- cr-s4-redo S5 (2026-12-24): a confidential scope's own list, `.regatta/edit-deny` in its anchor, adds one path a line to
  the wall of each of its members, for folders outside the projects folder. `scopes write` sets it to mode 0600 and keeps it
  out of git. A line no rule can spell, or that touches the scope's own folders, is skipped with a `⚠` by line number, never
  by its text; a path that is not there, or gives no answer in 10 s, gets its rule and a `⚠`. A list in
  another member than the anchor is not used, and said. The count of skipped entries is said by each run while it stands. A list that does not read is a `✗` and leaves the scope's
  rules files as they were. The `⚠` on denies outside the projects folder that a write drops now says that no line of the
  list gives them, and no longer calls them typed by hand. `scopes anchor` survives a workspace file whose `folders` is no list.
- cr-s4-redo S4 (2026-12-24): `scopes write` takes the wall down again. A repo no confidential scope takes any more loses
  every `Edit(//…)` deny in its `.claude/settings.local.json` where one of them is the wall's mark, a deny on that
  checkout's own rules file, and the names of the wall's four keys stand beside it. A mark without them may be a person's
  own: nothing goes, and a `⚠` names the file. Every other key and entry stays, a deny strictly inside the checkout too; with `--from`, the session's own checkout alone. A `⚠` line
  says so, once at the next start. A walled one that is torn, tracked or linked is a `✗ <repo>: wall not taken down: <why>` line and costs no other. Nothing is taken down on a registry that
  does not read or has a fault, nor where `CLAUDE_REPOS_JSON` names another than the configured one. A checkout that was
  renamed as it left, or whose path no rule can spell, has no mark: its denies stay, with a `⚠`. `NaN` or `Infinity` in a
  walled file is a `✗`, wall current or not. `scopes of|anchor|workspace <path>` no longer follow a
  hook's `GIT_DIR`, and give git 10 s.
- never-started-check source guards (2026-12-29): conflict recovery reads every page of posted statuses and
  preserves pending or failed same-name statuses beside green check runs, bar a failed one whose jobs provably
  never started, which no longer blocks the restack. The proof covers earlier failures back to the latest green.
- never-started-check conflict recovery (2026-12-29): proven never-started jobs no longer block a ready DIRTY
  PR's independent list-conflict restack. Running peers, genuine failures and unread proofs retain their guards;
  a PR without conflicts still takes `pr merge` guidance without spending a CI repair.
- never-started-check fix round (2026-12-28): remove the settled TODO and four completed items restored by a
  merge of main. The completed routing fix sends never-started failures to `pr merge` and requires no protection changes.
- never-started-check review fix (2026-12-28): the exemption reader exhausts the combined status pages before
  treating a check run as the context's only source. A real failure on a later page, or an unread page, keeps
  the context out of the local-pass exemption.
- never-started-check (2026-12-28): correct the older local-pass entries: a success status never clears a check
  run of the same required name, regardless of app binding. `pr merge` records the verified pass but posts only for
  status-only contexts; its refusal names the owner's admin merge or a rerun that starts and passes. `red_checks`
  and `pr stuck` share the annotation and history proof, keep real failures beside never-started jobs, and route
  a PR with only never-started failures to `pr merge` without spending a repair rerun or restack.
- The checkpoint hook's refusals stand where the locale is not UTF-8. It could not print one, as each opens with a sign,
  nor read a call that holds a non-ASCII path, and either way the call went through.
- cr-s4-redo S3 (2026-12-23): `scopes write`, so every session start inside a confidential scope, writes the wall: each
  member's `.claude/settings.local.json` holds one `Edit(//path)` deny per other entry of the projects folder and one on
  itself, by a temp file and a rename, mode 0600 for a new file. Every other key and entry stays; `Edit(//…)` denies the
  wall did not write are replaced, bar one strictly inside the member, which stays, and counted in a `⚠`, which `sync.py` now keeps until a start has said it. It writes only where git says it ignores both the file and
  its `.tmp`, asked again after `.git/info/exclude` is added to. A file that is tracked, linked, no JSON or un-ignored by
  a `.gitignore`, or a git that gives no answer in 10 s, is one `✗ <member>: wall not written: <why>` line, that file
  left as it was and every other one written. What Claude Code saves meanwhile is merged once more. `--dry-run` makes
  nothing and says the same. No rules file is touched where `CLAUDE_REPOS_JSON` names another registry than the
  configured one, and a `⚠` says so. `scopes`' git calls no longer follow a hook's `GIT_DIR` to another repo's exclude
  file. What still passes the wall is in the README.
- cr-s4-redo S2 (2026-12-23): `scopes write --dry-run` says, per member of a confidential scope it may write, how many
  `Edit` denies its `.claude/settings.local.json` would hold around the projects folder, and how many entries get none
  (a link, a case twin, a name no rule can spell). The new `lib/scope_wall.py` computes them from the registry, a folder
  listing and the members' own `.git`, never from git or the caller's environment. No run writes the file yet.
- `scopes write` (cr-s4-redo S1, 2026-12-23): one file's fault stops no other's write. A workspace file that does not
  read or has the wrong shape, a write that fails, a retired file that cannot move, or a git call that gives no answer
  in 10 s is one `✗ <file> not written: <the error's kind>` line (`not retired:` for a retired one), and the files after
  it are still judged; before, it ended the run in a traceback, or held it. A write that fails leaves the file as it
  was: it is no longer emptied first, and a link whose target is away is neither written through nor removed. Where
  VS Code's state breaks as it is read, it is asked for once and every file counts as open.
- `/finish` names the open bugs a branch fixes (issue-loop S27): step 7 runs the new, read-only `todo-md touched`, which
  lists the repo's open logbook bugs whose `Where:` names a file the branch changed, and each one the diff fixes gets a
  `Covers: issue [<key>]` line in the pull request's body, which lighthouse's `ops land` closes on proof. A bug the
  branch only touches gets none, and no line uses a GitHub closing keyword. `touched` counts, unlisted, the bugs the desk
  would not close by such a line. `pr ready` with no report keeps each bug's newest claim line from the commits on any
  branch but a `bl-bug-` one, whose road is unchanged, so a `Covers:` a later commit took back never reaches the desk, and one quoted in a fenced block stays a quote.
- `test_repos.sh` covers `github-repo`'s confidentiality check on an origin that names no repo beside a public second
  remote: refused, since another remote never vouches for origin (2026-12-24).
- sync-lock-target-move-redo S1 (2026-12-23): in a repo with a window file of its own (`<repo>.code-workspace`, git-ignored),
  the launched worktrees' lock list is also kept current in a `.vscode/settings.json` that git ignores and does not
  track. That file's list wins in every window, so one left from before the window file came showed a dead
  lock and hid the live ones; that ends at the next session start. The hook makes, hides and deletes no such file there.
  A dated `claude/<host>/<date>-<slug>` name in either list is the hook's even where its record was lost. A tracked,
  visible, linked or commented file whose list hides the locks is said once at a start, and `sync.py --indicator` names both
  files. There a start says "launched-worktree lock not shown" only while the list in effect lacks a live lock; any other
  fault, one with no lock live included, is said as "locks may be out of date". A repo with no window file has the same
  files written as before; there a fault with no lock live now reads "locks may be out of date" too. New
  `hooks/folder_locks.py`, cases in `tests/test_sync_worktrees.py`.
- hook-word-count (2026-12-23): the checkpoint hook judges `git -C <worktree> add rules/git-x.md` (and the
  `cd <worktree> && git …` form) by the worktree it names. A `git` inside a plain path, a worktree named `a-git-x` too,
  counted as a second git command, so the write was judged by the session's checkout and denied on main. A git that may
  be a command still counts: in a quoted string of several words, after `--exec`, `foreach` or `bisect run`, as
  `/x/git`, `x-git` or `/x/git-commit`; so does every one beside a redirect. `git -C <repo>/.git reset --soft` from a
  worktree, allowed before, is denied while that repo's checkout is on its main.
- finish: a landing's ask is relayed with `--no-stand`, since the run ends on it, and the report's "Taken unattended" list
  names what stood at once; a step 8 rebuild keeps each `Stood-Item:` line and step 9 proves it (no-skipper-stands).
- worktree-prune-narrow S3 (2026-12-23): the session-start pass (`hooks/sync.py`) now removes the clean, unattended
  worktrees S1 only reported: merged at another commit than theirs, their tip among the merged pull request's last
  100 commits or replaced by one of its last 50 force-pushes. `--worktrees` says `remove … merged: PR #N merged, held
  this tip (commit|beforeCommit)`. A commit GitHub never held is in no list and keeps its worktree, and a session
  running elsewhere still gives one up only at exactly the merged tip. The pass leaves the branch; as before, it goes
  to the archive for a week once it reads `[gone]`, or once it is idle and its files prove it on main. A `[gone]`
  worktree its files do not prove is asked about in the same batches, no longer by one REST read each, so one merged
  into another branch, or with an open or stacked pull request, now stays. `remove_merged` without a pass keeps the
  REST read. Cases in `tests/test_sync_worktrees.py`.
- queue-issues S8: `pr ready` writes `Closes <ships repo>#N` into the body it builds for each step its landing's briefs
  name on a `Steps:` line and whose doc marks it done at HEAD and not on main (an earlier landing's step stays as it is) (the branch's own briefs the PR adds or changes, those
  `/finish` removed, and the ones a preparation's receipt holds or, with no receipt here, its published intent as this
  clone's refs hold it), so GitHub closes the step's issue at the merge where it takes the keyword; it does not
  across repos from automerge's bot token, and helm's writer closes that step from its doc. The issue is found by one
  search a step and matched by the marker helm's writer put in it. Nothing is added or searched for with no
  `helm/ships-repo`, no step, or a landing repo that is public, guarded, in a confidential scope or unread, and no
  answer stops a landing (`lib/landing_steps.py`).
- worktree-prune-narrow S1 (2026-12-23): `sync.py --worktrees` also reports the clean, unattended worktrees whose
  branch merged at another commit than theirs, where the merged pull request's last 100 commits or last 50
  force-pushes held their tip: `keep … would go, report only: PR #N merged, held this tip (commit|beforeCommit)`, with
  a last line that counts the requests, the slowest, and what each list proved (`hooks/merged_tip.py`, 25 pull
  requests a request). A `[gone]` branch its files do not prove is asked about in the same batches there. The
  session-start pass removes nothing more than before; it keeps more: a worktree whose lock or prompt queue does not
  read, or whose branch, still on GitHub or left by a session running elsewhere, has more pull requests than GitHub
  listed. Until S3 it still removes a `[gone]` worktree merged at exactly its tip that `--worktrees` keeps for an open,
  stacked or side-branch pull request. Cases in `tests/test_sync_worktrees.py`.
- principal-draw (2026-12-23): the finish skill's fix-round brief carries the build's own `Tier:` line, so a principal
  build's round keeps its tier's rules at every reader (`skills/finish/review-loop.md`).
- review-quality S1 (2026-12-20): `review-gate merge` now logs per-finding `items` (`id`, `severity`, `sources`, `wrong`,
  `sent`, `file`, `line`, `claim_hash`, plus host-local `claim` and merged `members` for content pairing), a unique
  `merge_id`, a hash of the session that merged (`run`), and optional `--readers` metadata (`{role, cli, model, effort}`)
  on `review-gate.jsonl`. The line is written in ASCII escapes, so a claim's own line separator no longer cuts it in two
  for a reader. Empty merges write `items: []`; `tests/test_review_gate.sh` has the cases.
- `review-gate plan` reads a node's pending tenancy handover as a login to read once more, with its own way out,
  never as a refusal no reset lifts.
- park-wakes-redo S1 (2026-12-23): `/todo handoff`'s brief template has a `Base: <branch>` line, for a redo that builds
  on that branch's unlanded code (wharf-runs' `pickup seed` reads it).

- `review-gate` (Jev gates split S18): passes raw expanded `--as`/`--repo` to shadow with the review copy's common git dir
  as S17 prior (skipping shadow when git gives no identity), shows judged labels or `?` in skip notes without raw paths,
  and routes Claude shadow by the local owner path only when the judged checkout has one registered key.

- guarded-draw (2026-12-22): `repos --branches` lists every branch whose job dispatch's queue holds parked, in a
  `parked` group with the park's reason. The survey skips a branch whose tip is under a day old, and a park, a merge
  or an answer commits, so the branches that needed somebody were the ones missing (26 of 84 that day). The group
  reads the queue once a run (wharf-runs' `queue_holds`), whatever the tip's age; a queue that gives no answer is
  said, in fixed words (its own name stores and topics). A confidential repo's parked branches are named where its
  idle ones are, with no reason; a guard-listed confidential repo's are counted alone, as is a job a confidential
  scope asked for in an open repo. A guard-listed repo in an open scope is listed in full, as its other branches are.
- scope-host-names (2026-12-23): on a host named after a confidential scope the checkpoint hook's WIP
  pull request's body carries the core's `host_word`, its branch recipe and a spawned worktree's `claude/*` name its
  `own_word` (two such hosts may open one name on one day), its own commits
  `commit_identity`; a torn registry names no branch and renames none, and a checkpoint is still made, by `checkpoint`. A spawned
  worktree takes the next free name where origin has its own already. `/finish` runs its commits and rebases
  under `regatta commit-identity`, asked again for each sibling repo. `repos`'
  branch and commit ask it too, the worker agents' branch recipe for the word with the host's mark (it stops where the registry does not read), as do the subject of a dead session's checkpoint
  and the two lines `pr ready` writes on a pull request. `pr restack`'s rebase commits as the stand-in, as does
  `finish-stuck-rebase`'s replay, and `/new-project` asks the identity before a new repo's first commit.
  `github-repo --automerge-lander-hold` names its branch by `own_word` and commits as the stand-in. Beside a core from
  before the rule the hook, `pr`, `repos` and `github-repo` work by the host's own name and git's own identity.

- `github-repo`'s first push may take 30 minutes, not two: it carries a whole history, and one cut at that bound says the push
  failed, with no traceback (test-env S21, 2026-12-22).

- vendor-github-parity-redo S11 (2026-12-25): the gh gate, still dormant, judges calls on a host whose registry holds a
  confidential scope, where it refused each one. The scope is open only where every repository the run record says a
  session started in is inside it, judged by the entry's text and never by where its path leads now. Else a call refuses that names one of its repositories in its words, `GH_REPO` or,
  where neither that nor `-R` names a repository, the folder's remotes and `gh-resolved` keys; and so do `--search`, `--org`, a blank or a
  parenthesis in a list's filter, `pr create --head OWNER:branch`, a `repo` verb's repository without its owner, a
  discussion named by a comment's ID, `skill publish` with a folder named, a verb that may run git where git's url
  rewrites turn one repository's address into another's, a clone given a git flag off a short list (its depth, branch,
  filter and output), and a clone or an `extension` verb where a remote in the login's own git config names one of the
  scope's. GitHub is asked nothing, so a former name or a fork passes, as before the gate. `{owner}` and `{repo}` in
  `gh api` are the one repository on github.com the folder's remotes name. A call that names no repository refuses
  where git does not answer, a verb on the host's own login apart (but `extension` under a fence).
- vendor-github-parity-redo S13 (2026-12-25): `gate/gh`, the gh gate's frame, dormant (nothing puts it on PATH before
  S4). A `gh` started by name is judged from its final words and the files they name, then the next gh on PATH runs. Its
  context is the run record alone: the caller's environment moves neither the record, the registry nor the login's
  home. A write carries the machine account's token (none, no write), a read the host's login from the login's own gh
  config; the caller's own tokens, `GH_CONFIG_DIR` and `GH_HOST` are dropped. Where the caller's `HOME`,
  `XDG_CONFIG_HOME` or `GH_CONFIG_DIR` names another place, a verb on the host's own login (`auth`, `alias`, `config`,
  an extension's install, `codespace ssh`) refuses. `-R` or `GH_REPO` names a repository as OWNER/NAME alone. Until S11
  every call refuses on a host whose registry holds a confidential scope; until S12, unattended, no write the brake
  names (one that may reach the run's own pull request) passes, and each `pr create` is a draft. `gh help` of gh's own
  verbs and `gh version` pass anywhere. `gh api --help` now points to `gh help api`. Cases in `tests/test_gh_gate.py`.
- vendor-github-parity-redo S2 (2026-12-23): `hooks/gh_policy.py` judges `gh api` as a request and writes the call out
  again, `api --method M <path> --input -` with its JSON body on stdin (`Verdict.stdin`), still dormant until the gate.
  An endpoint a server could read another way refuses (a dot segment, `//`, `;`, `#`, a double encoding, a host but
  api.github.com), and so do a nested field key (send the body with `--input`), a header off a closed list; on any
  verb's write so does a `--jq` that reads gh's environment. Unattended, a REST write passes on the `WRITES` families alone (a
  repository's issues, pulls, their comments, labels and reviews, a new label, milestones; never a merge or
  update-branch), GraphQL as queries and fragments only; in the run's own repository `POST pulls` gains `draft`, and
  a write to its own pull request, by a comment's id (a reply too), or that may drop a hold label refuses. Under a confidential fence
  only `repos/OWNER/NAME/…`, `rate_limit` and `meta` pass, never one of `Context.slugs`, an endpoint that shows another repository or a pull
  request headed from one. A file or stdin is read through the caller's `load`.
  `graphql --paginate` refuses: gh takes it with no `--input`.
- vendor-github-parity-redo S1 (2026-12-22): `hooks/gh_policy.py`, the gh gate's policy, dormant (nothing calls it
  until the gate, S3, and nothing is on PATH before S4). `judge(words, context)` judges gh's words against
  `hooks/gh_reference.tsv`, a snapshot of gh 2.108.0's `gh help reference` (208 verbs, 59 aliases, each verb's flags
  with its groups', kind bool, value, file or `=`-only; `gh_policy.py snapshot VERSION` regenerates it under a scratch
  gh config, so a host's own aliases, `co` included, and extensions stay out), and gives the words to run or one
  refusal line. An unknown verb (a user's alias, an extension), an unlisted flag, a flag before the verb path, a
  cluster or glued short value, a bool flag with `=` and a flag given twice refuse. Unattended, the landing verbs,
  `repo delete`, the account and gh's own config, `browse` and `--web`, `copilot` and `skill` refuse, as D1 B kept
  them (and `codespace code|jupyter|ssh|cp|logs|ports|ports forward`, `repo edit --visibility|--default-branch`, `pr close
  --delete-branch`, `release delete --cleanup-tag`, a remote or forced `repo sync`, and in the run's own repository a hold label edited, deleted or
  taken off a pull request); `repo create` and `repo fork` refuse on every road, pointing to `github-repo`; in the
  run's own repository `pr create` and `pr revert` gain `--draft` and a write any of whose selectors may be the run's
  own pull request refuses (a URL naming it whatever `-R` says, an empty selector). A refusal never repeats a flag's
  value. Columns for reads, verbs that read every repository (refused under a fence) and `local` verbs and flags
  (refused remote-only) are the later steps'. `gh api` refuses until S2. Cases in `tests/test_gh_policy.py`, which
  compares the snapshot with the gh on PATH (a newer gh's differences print as a note).
- landing-review-edges (2026-12-22): `/finish`'s fallback for a `build-review` that will not import says which word
  of the `wharf-runs/landing-reviewer` row decides, and exit 5 no longer promises a second round from the lander.

- merged-worktree-sweep (2026-12-22): the session-start pass (`hooks/sync.py`) removes a clean worktree whose
  branch is still on GitHub once a merged pull request's head is exactly its tip, GitHub's branch is at that tip
  and no open PR is from it or based on it. The new `hooks/merged_tip.py` asks about 50 branches in one request,
  only those at origin's tip; no or a partial answer keeps them all, and the branch stays. On that same proof a
  session still running elsewhere no longer holds a worktree it left over 2 h ago, a branch the merge deleted
  included. A worktree whose PR merged at another commit is not judged by this. Every removal of the pass, the
  `[gone]` road included, now keeps a worktree git has locked or a process stands in, reads every login's sessions
  again right before it, and sees files `status.showUntrackedFiles=no` hides. `branches.archive` keeps a branch on
  GitHub while an open PR is based on it, or while GitHub does not say (its deletion closes that PR). The
  automerge workflows (this repo's and `templates/code`'s) delete the head branch of a merge they make themselves,
  only while it is still at the merged head and no other open PR uses it; a failed delete never fails the merge.
  A repo that copied the template takes the change by copying it again. Cases in `tests/test_sync_worktrees.py`.

- ci-runner-disk (2026-12-21): a Linux runner host's weekly image rebuilds share one lock, the login's, and one
  build without cache an ISO week: the first stamps its image in the runner folder's `.dist`, a later runner with the
  same inputs takes that image by tag and one with other inputs builds over the cache, so a host of many runners keeps
  one image, not one each. The image's first label names the week's generation, in every build, so one over the cache
  takes that week's packages, never an older image's. A build without cache waits for room (twice the
  image's size and twice its largest layer, the measured peak of a build, and `CI_REBUILD_RESERVE_MB`, 1024 MB, for the
  jobs beside it) and builds over the cache meanwhile; after 14 days of
  that, counted from the host's first install where none was made yet, the rebuild's unit fails and so does
  `--runner check`, which says whether this host had one, never this runner's image. A `.dist/rebuild-wanted` file
  asks for one more build without cache in a week that had one. Each rebuild prunes before it builds too, and builds though that
  prune fails. The runner
  unit prunes images no runner holds at each start, under the same lock and never waiting on it, so last week's
  image leaves once its last container does. `--runner install` builds and prunes under that lock, and
  `--runner remove` takes its image away under it. A host takes all
  of it at its next `--runner install`. The host's rebuild record leaves with its last runner's `--runner remove`.

- council: an arm's paper prompt says how to run a prototype: a web server on 127.0.0.1 at the ports in
  `$REGATTA_ARM_PORTS`, which the core now gives each arm, for `curl` and, where the arm has one, the relay's headless
  Chrome. It says to name 127.0.0.1, as a server given no address answers the whole network, and to stop it when done.
  An arm's record keeps its ports, or why it had none (`ports`). `council fences`' loopback command passes `--noproxy
  ""`, so it still asks the proxy now that an arm's `NO_PROXY` names loopback; without it every arm would read broken.
- agy-model-tiers (2026-12-22): the council's Gemini arm runs on Gemini 4 Neon XHigh (`gemini-4-neon-xhigh`, Carbon High
  before), the owner's word for every principal design: Neon is agy's model where Claude's is Fable or Opus. Its bound is 7,200 s, as the
  Claude arm's (3,000 s was measured on Carbon High). A host's own
  `wharf/models.json` still wins over the table, whole. Cases in `tests/test_council.sh`.

- checks-ci-only (2026-12-22): `checkpoint.py` sends a session's hand-run whole suite to `check <worktree>` where the
  repo declares CI, `/finish` takes the check's verdict from the pull request alone (a `PENDING CI` is waited on or
  handed on, never run here), and `pr`'s messages name that road. `github-repo` prints the line to run again when the
  registry change's CI has not answered yet.
- `skills/finish/merge-refused.md`: a `NOT merged — … still running` refusal is read by what its automerge part says
  (pr-ready-empty-range), first match wins: "will not land it" (a draft, a hold, a conflict) is no landing at all; a
  repo without automerge.yml has the session wait and merge; armed, "should arm or merge" or GitHub's own pending words
  are automerge's landing; "state unread" is read once more, then reported as unknown; "not armed" is still owed, and
  the lander watches it.

- clone-drivers-sweep (2026-12-21): `hooks/sync.py` now runs a detached, bounded daily sweep (`lib/clone_drivers.py`,
  stamped at `.local/state/regatta/clone-drivers-sweep`, locked across simultaneous starts) that runs
  `bin/list-merge install` on every registered open-scope clone under the projects folder so ships-default G3 holds
  fleet-wide without a hand step (`REGATTA_CLONE_DRIVERS_SWEEP=inline|off`). `bin/repos --clone` installs the drivers
  in each clone it creates, and `bin/repos` status flags any open-scope clone whose `list-merge install --check` fails.
  Confidential and unscoped repos are excluded before opening or writing (matching symlinked absolute and cross-host
  confidential paths and worktree entries, anchoring `.git` and internal `.git/` links against symlinks/worktrees/empty
  or incomplete dirs, and failing closed on torn, non-canonical or malformed registries); `tests/test_clone_drivers.py`
  has the cases.

- `scopes set --yard` and `scopes check` now enforce the core's one yard rule (`common.scope_yard_allowed`):
  any host with access to the scope (in its `berths`, its own dedicated node, explicit anchor `hosts`,
  or the fleet for a berthless open scope) may be its yard — Mac or node, even when not listed in
  `lighthouse/hosts` and with no node folder on this host. Removed the `(fence or berth) and yard`
  mutual-exclusion ban and the `fence: logins`-only shared-yard restriction; `--berth`, `--fence`,
  `--confidential`, and `--open` may now be passed alongside `--yard` (evaluated on the prospective
  post-edit scope), and `--fence hosts` and `--open` keep a berthed node yard. `--yard` refuses a node named as
  another confidential scope's own, as `scopes check` does, and turning a scope confidential is refused while another
  scope's yard is its `<scope>-agent`; `pr stuck` never names a refused yard as the owner.

- coding-scope S7 (2026-12-20): `/finish` keeps the records-import trailer rule in `curate.md`, restoring the
  skill spine's size budget. Step 9 reads Git's trailer block on the raw and rebuilt histories, requiring a
  value on every rebuilt import commit and the same set of values, with local ranges for offline landings.

- review-quality S2 (2026-12-21): `council read` runs one blind read-only review turn per vendor arm at a recorded
  commit (`--home`, `--commit`, `--base`, `--role reviewer|code-review|verifier`, `--arms`, optional `--findings`,
  `--intent`, `--check`, `--dry`, `--json`). Builds a two-commit scratch repo (`base` from `merge-base`, `tip` at
  `--commit`) held read-only by every arm's wall (`box/copy/` in `ro`, `Write`/`Edit` dropped on Claude, `agy_hook`
  `--read-only`, `harness --read-only`), with no web access and `vendorreview.read_prompt` as the role
  prompt, the body a live turn sends (never the design paper's). Refuses confidential scopes (even allowlisted),
  torn registries, verifier without `--findings`, discovery roles with `--findings`, secrets in either tree, a commit
  `--base` already holds (an empty diff), a findings or intent file that does not read as UTF-8, and a Claude arm whose
  connectors take Bash from it. An arm that answers `INCOMPLETE` is `failed`, its report kept, by the rule the live
  rounds hold on; one whose report is not in its role's format stays `ok` with `off_format` in `run.json`, and the
  receipt reads `complete with limitation`. `council receipt` handles `kind: "read"`. Cases in `tests/test_council.sh` and `tests/council_read_cases.py`.
- template-ci-line (2026-12-22): the code template ships `.github/ci/line` (`{{CI_COMMAND}}`), which new-project's step 3
  and the template's `TODO.md` say to fill beside check.yml, one command of the check line a line; without it
  wharf-runs' `check` runs the local line. `ci-provider --to actions|self-hosted` writes it where the repo has none
  (and no `.github/ci/share.sh`): the check command's top-level `&&` parts that are commands of AGENTS.md's line. A
  multi-line command, a substitution, a pipeline, a redirect or a part that changes the shell's state (`cd`, `export`,
  sourcing) writes none. `ci.json`'s `ci_line` keeps the exact text the tool wrote: while the file still equals it, a
  later Actions switch refreshes or removes it; once the repo edits it the key is null and the file is the repo's for
  good. A switch to CircleCI removes the tool's own file (`check` and the checkpoint hook would go on crediting it).
  A file still holding `{{CI_COMMAND}}` is never removed, and one with the repo's notes around it gets that line alone
  replaced. A command added to the CI file by hand and dropped by the switch is said. A `share.sh` or a link on the
  path only pauses the judgement
  (`ci_line_legacy_check` keeps the earlier command where no text was recorded). `repos`' status line adds `NO
  .github/ci/line (check runs the local line)`, `.github/ci/line UNFILLED (…)` or `.github/ci/line unreadable (not
  UTF-8)` for a repo whose check.yml on origin/main runs on pull_request, and a `share.sh` of any encoding counts as
  present. The regressions alone: `test_ci_provider.sh --ci-line`.
- The checkpoint hook refuses a hand-written file in `run-seed/queue-cycles`, where a one-host scope's week entries lie.
- claim-lines-edges (2026-12-18): `pr ready` writes a fix's exact key-form claim it cannot resolve (the seed brief on
  no ref after a second curation, or a landing host with no `-raw`) into the body as it stands, in its newest-first
  place, for `ops land` to resolve through the lead's riders marker, instead of dropping every claim. Only the list
  right after a claim's keyword decides its bugs, never a ref or key in its why or a Duplicate's `of`; a malformed
  line naming an unknown key withholds only the claims of bugs whose own key is unknown; the seed brief is read
  whenever a claim line carries a bracketed key, and only from the starter's `Seed:` commit with its `Seeded-By:`
  trailer (`pickup next`'s untrailered `Seed:` is none).
- evolve-attended-ci-checks (2026-12-19): attended sessions now refuse a bare check-line shell suite covered by the
  repository's CI, naming `check <worktree>` for PR CI and the targeted local rerun and logged-reason options. The
  attended guard reads the checkout's check line and CI declaration, branch-added suites included; unattended
  matching keeps main's contract. Parse-only nested shells (`bash -n -c`, `bash -nc`) pass, and noexec options are
  read in order (`+n` and `+o noexec` restore execution, a later `-n` or `-o noexec` parse-only), for nested shells
  and direct scripts; both modes now read `+` options and an option's argument, so `bash +x <suite>` and
  `bash -o pipefail <suite>` are denied unattended too. Uncovered commands, individual cases and repositories
  without declared CI keep their behavior. The finish skill's attended local roads add `--local-why` where CI is
  declared (`check-road.md`). `tests/test_checkpoint.sh` has the cases.
- ci-push-head-owned (2026-12-19): `pr ready`'s `record_finish_ready` now serializes its `autofinish.json`
  read-modify-write under `autofinish.json.rw.lock` (shared with `check_ci.py` and `autofinish-run`), re-reading the
  state inside the flock so concurrent `check --ci` push receipts are never clobbered. Case in `tests/test_pr.sh`.
- work-sizing S3: `bin/review-gate` now stamps both versioned `(code, tests)` pairs (`planned_pair`, frozen from the
  earliest brief `Estimate: code=C tests=T` header or its Course/blueprint steps via `blueprintlib` while ignoring
  quoted/fenced prose and keeping legacy scalar `lines:` unknown, and `actual_pair`), `band_version` (`1`), D2-A's
  staged `split_band` beside `band`, and `review_road` (`lane`, `tier`, `why`, `build_loop`, `round_cap`, planned
  `reviewer` and `code_review` efforts, `floor`, `gated`) across `plan`, `stamp`, `merge` and `skipped`. `plan` prints
  its translated boundaries (`150/400 and 1,500/4,000` by default, operational band cutoffs, both pairs and a
  scope-check note on crossings; `limit --translated` prints them too while keeping the raw trial read), treats missing
  or binary diff counts as unknown (`None`) under full top-tier review rather than `0` lines, exposes `read_band` for
  mixed-version stamps, and no longer lowers review effort by the week's budget (R6; weekly readings remain
  observational and still route/hold principal reviews). `tests/test_review_lane.py` and `tests/test_review_gate.sh`
  cover exact cutoffs, the inclusive cap, missing counts, class floors, mixed versions and weekly-budget replays.
  `planned_pair` reads a bare `Steps: S<n>`'s doc from `Ship:`, `Backlog:` or `Task: Build` before any other `.md` a
  `Task:` line names, takes doc-first `Steps: <doc> S<n>` and a blank `Steps: ` as no line, and keeps an `Estimate:`
  brief's dispatch pair when `build-review end` restores the brief after a later prepare or a fix-round brief follows
  `/finish`'s rebase. A Course step's sizes are read from the doc at the seed (a `Seed: ` or
  `Brief: the next step of … (pickup brief)` commit adding the brief with no `Stood-By:` trailer; a brief `/finish`
  recreates or a fix-round brief is none): before it, or in it where the seed changed the doc, and for a rebased seed the base as of its
  authoring with the branch's own edits to the doc up to the seed merged in (a conflict or a doc the base gained since reads unknown), never the base's
  current copy. A seed made beside another branch reads its own tree on the sha its `Seeded-From:` names, else unknown;
  a rewritten seed on a base older than its authoring reads its own tree only where the doc is the same on both, else
  unknown. A next step's brief on a branch that began without one takes the oldest seed `claude/pins` holds, else reads
  unknown, as does a preparation receipt that does not read (said on stderr), a doc named by another repo's absolute
  path and a brief line naming further steps past its doc. `plan` reads a bare `--base` as `origin/<base>`, as `merge` does, so `/finish --local` names `refs/heads/<main>`. `scope_check` is `null` where the diff crosses but holds
  more than the planned step (a chain, a seed beside another branch). A malformed sibling step in a Course doc costs no pair
  (a blueprint that does not validate reads unknown). A restore, a fix round's edit or a carried `--next` brief takes the seed
  that wrote the same text in the branch's pinned histories (the receipt's, `claude/pins`, `-raw`, HEAD), else reads
  unknown, its `Estimate:` included. A fresh seed sets aside an older loop's leftover `-raw` and receipt, on HEAD or after its brief left.
  `plan` stamps the pair unknown, or the scope check not judged, rather than fail when its read raises. `merge` takes `--principal` (finish's review step passes it) so its `review_road` is the one planned, and a stamp read that fails leaves only its own fields `null`. The floor set and an unread lane take
  the top effort whether or not a gated list names the path.

- ci-solid S8: retain the meter's successful GARM closures in its atomic receipt so a failed pools-file
  mark can reopen later, preserving ownership through refused reopenings and respecting operator file stops.
  Desk recovery retains a 404 issue key when the logbook is unreadable; a readable repo or 410 retires it.
  A deleted VM the receipt saw alive is billed at the receipt's rate to its audited delete, not to the next
  good tick after an outage (D1 A), one inserted last month too. A closure marks no pool GARM shows stopped
  already, an operator's file stop takes a closure over from the receipt, and a receipt that will not read is
  never written over.
  The landing review: the weekly fit judges samples each desk tick gathers in bounded windows
  (`fit-rows.json`), never a week of jobs calls that outran the rate limit the meter and desk share; an
  idle carrier files one quiet bug per label set; one failed file mark no longer fails the next row's;
  a closure whose receipt alone failed says so; `--fit-seed` goes with `--garm fit` only; a malformed
  seed is unread (exit 3).
  Round 2: a failed tick reads GARM before marking an operator's GARM-alone stop, a long desk stop skips
  fit windows it could not keep, runner drift files once per pool, nanosecond audit stamps parse on
  Python 3.10, and a failed tick's receipt says rent closed. A VM in a rented project that carries no rented
  pool's prefix is billed by its status, so a stopped legacy one no longer closes rent (D1 A).
  The second landing review: a state folder or lock that will not open closes rent; the fit reads a run 26 h after
  its creation, not 3 h, so jobs that queued for hours count; pool drift needs two ticks; `unserved` waits for a pool
  that carries the share; a torn fit store withholds no alarm or ping; a pool GARM holds twice keeps the meter's marks
  at a refused reopening; a run that ended inside an unread gap is billed; both minute timers set `AccuracySec=5`.
  Its second round: the reservation is held against the month's ceiling, never a day's slice; a gcloud listing that
  missed a zone is unread; a refused pools file closes rent from the last good copy; an unread meter receipt leaves
  the desk's other alarms; the meter's marks write no backups (`write_pool`'s `backup`).
  Its fix round: a tick that reads its pools file disarmed, or armed for another host, drops the last good copy, so
  a later refused file cannot close rent for it; a pools file naming another repository, or a `money` that is no
  object, closes rent as any refused file does; a reopening that failed part way records what GARM shows, not
  `closed`; a damaged last good copy is written again. Its review: a GARM outage no longer marks an operator's
  GARM-alone stop as the meter's (a row is marked once GARM took its closure); a checkout or origin that does not
  read, or a pools file nested past the parser, closes rent; every failed tick writes its own cause; the timers judge
  routing by origin's main alone, never a controller checkout left behind it; the header names the three verbs.
  Its second round: a backlog whose waits hover at 15 minutes is one page (15 clear ticks close it); a refused close
  comments once; a closure whose answer was lost stays the meter's; the receipt says `closed` only where GARM shows
  it; a checkout or git that does not read closes rent from the file in hand; a full disk stops no idle deletion; a
  delete stamped after the tick is billed whole; a canary is never the fit's baseline, and the fit reads no runners.
  Its second fix round: a closure GARM refused with a 4xx is never recorded as the meter's; a first tick makes the
  state folder before it closes; a file in hand that cannot close falls back to the last good copy; an odd GARM
  answer hides no cause; the fit's baseline is a fixed pool that has samples; a returning backlog's count is saved
  before any delivery; `install.sh --check` lists `burst`, `deadman` and `ask`. Its review: a lost read of the floor's
  receipt alarms after five minutes, not at once, and recovers nothing; a row whose closure GARM refused loses its
  file mark; the fit's baseline is chosen per suite; a file with no state folder still closes rent; a pool the meter
  closed raises no carrier alarm; a malformed GARM row is an outage; the audit read reaches back over a month's end.
  Its second round: an open tick writes nothing to GARM where the pools file changed since it was read; a pool the
  file calls fixed or slow is never closed as rent for a renamed provider; the meter keeps no claim on a pool an
  operator stopped first, or that a failed reopening left on; `budget-80` judges this month's bill alone; a run that
  changes status while the desk lists is still read.
  The third fix round: a fixed pool added and applied while a tick reads, or since the last good copy, is never taken
  for rent; a reopening GARM answered gives up the meter's claim though GARM is silent after it; an idle carrier takes
  two ticks in a row and closes after 15 clear ones; a pool-drift bug holds every line of its pool.
  Its second round: a closure goes by GARM's pool list alone where another GARM read fails; a refused file that calls a
  cloud host fixed exempts nothing; an idle carrier seen this tick is no clear tick.
  The fourth fix round: a slip in a new fixed host's provider row no longer turns its pool off through the last good
  copy; an idle carrier's reset is saved before any delivery; a closure is read back by the pool list alone too.
  Its review: what rents is told by GARM's own provider list first (`Api.kinds`), so an edit of the pools file that is
  saved and not applied yet, or refused, takes no fixed pool down; `fixed-half` closes after 15 clear ticks.
  Its second round: the read budget ending in any GARM read closes rent; rent applied while an open tick reads stays
  on; `fixed-half` closes once the pool is back, not when the queue empties; `unserved` waits 15 clear ticks; a pool
  taken over by hand leaves the meter's claim; a missed weekly fit is tried again.
  The fifth fix round: a closure reads GARM's pool list alone from the start, so slow answers no longer outlast the
  unit; a misspelled `money` key refuses the file; a provider taken out of the file is read until its VMs are gone;
  `fixed-half` counts a runner lacking a pool's tag as down; jobs still queued on the lane's old labels keep their
  alarm; a cloud unread for five minutes beside a disarmed meter is an alarm (`cloud-silent`).
  Its second round: `money.armed` and `desk_armed` must be booleans; an orphan's open alarm keeps its project read
  through a disarm or a torn receipt; a retired provider's VM is billed until deleted, powered off or not; apply judges
  a pool the meter closed as coming back.
- names-open S1: `repos --branches` (`fenced_line` and `branch_report`) now uses one checked registry snapshot
  and the core's `repo_name_guard` to show permitted confidential repos' names, counts and idle branches with ages
  (including label-bearing names under D1-A) while withholding PRs, review docs, worktree paths, file counts,
  proofs, task quotes, autofinish lines and C1–C6 facts, and keeping guard-listed repos (including guarded child
  keys) and unreadable/torn policies anonymous. `scopes write --from` (`filter_outside_faults`) keeps faults naming
  outside confidential scope labels and non-guarded member repos visible without broadening workspace ownership,
  while withholding guarded members, confidential node hosts/yards, sensitive scope fields, descendant paths, and
  unreadable/torn guard policies: a folder or window path an outside scope's glob takes stays hidden, and an
  unreadable policy hides every per-window fault. `fenced_line` judges a relative path by its cwd-anchored spelling,
  names a checkout only by its main checkout's registered key (matching symlinked external paths too, and keeping
  unregistered nested checkouts and sibling worktrees of guarded repos as one anonymous count line with no branches
  listed), and heads its groups `fenced, <group> (N):`, which aurora's quiet-week test and branches section never
  read as survey groups. With no registry at all, `--branches <path>` exits "no registry" as before. A snapshot with
  no `repos` mapping is an empty one, never a cue to re-read the disk, and an outside glob's resolved link prefix is
  matched as a name, `[` included. Fenced branches print as `claude/…/<rest>`, their host segment
  masked, and a window named after a guarded outside member (`pub/hidden.code-workspace`) hides its faults. An outside
  scope's globs, its label when it is a guard-listed word, and any entry or glob at or below an outside confidential
  checkout (`node/drafts`, `node/drafts-*`), stay hidden; the guard list hides only windows that reach an outside scope, so a session's own
  window faults about its own guarded folders show as before. A guard-listed word an outside scope holds hides after a
  `/` too (`other/hidden`), as does a raw `ops_mode`, `confidential` or window `settings` value of or about that scope,
  and an unreadable policy hides descendant paths as a readable one does. `--branches` follows a link before a `..`
  after it, and a registry with one malformed scope still counts every clone, anonymously;
  one with no `repos` is refused, a path given or not; where the registry is missing or does not parse, `--reap` is refused before it
  writes and a path's anonymous count ends in exit 1 naming the registry. An outside scope's own entry the registry
  lacks stays hidden unless it is a plain name, as do a workspace file below an outside checkout, any file name that is
  not its label's own, and a malformed value of the session's own scope that names a path in one. An unregistered clone below a worktree folder stays anonymous, and a window folder that
  merely holds an outside checkout hides no open sibling's fault.

- work-sizing S1: the three architects now teach explicit code/test estimates, docs counted as code,
  shared sizing units, shadow ceiling advice and the common bundling rule. The legacy step window
  remains in force in shadow; wharf-runs' tests pin the instructions to the shared reader.

- seeds-walk-cost (2026-12-19, logbook #2625): `branches.survey()` accepts an optional `only` predicate over
  branch names so callers judging a subset (`pickup seed`, `pickup seeds`) survey only matching branches
  instead of walking every `claude/*` ref up to the deadline; `test_repos.sh` adds a case.
- evolve-pr-rerun-owner (2026-12-20): `pr`'s `own_logins()` now reads an optional explicit `owner_account` key from
  `repos.json` beside `machine_account` (stripped of whitespace and a leading `@`, matched case-insensitively, never
  inferred), so machine-account hosts may run `pr rerun-red` and `pr restack` on owner-opened `claude/*` PRs while
  still refusing outside collaborators and failing closed when `owner_account` is absent. Documented in `README.md`;
  `tests/test_pr.sh` and `tests/test_restack.sh` have the cases.

- review-spend D1-B (2026-12-19): a gated path (`autofinish_exclude`, `in_place`) no longer forces both reviewers to
  `xhigh` at any size. The top tier holds on the floor set (a judge's own file, a leak gate, `.claude/workflow.json`),
  under `review_xhigh`, and where the lane or the list did not read; elsewhere a gated diff takes the same work-sizing
  tier (`size_split`'s code and test pair) as any other diff, with the readers its lane spawns. `plan` reads the lane
  in full (`lane(..., full=True)`) so the floor holds at every size. A repo without the core's judges
  keeps the old rule (its floor is every protected path). `plan --json` carries `path_top`; the printed path line
  names the tier it chose. Why: 82% of a week's Claude review spend ran at `xhigh`, 87% of looks on a gated path
  (docs/review-spend-2026-12-19.md). tests/test_review_lane.py has the case.

- `ci-provider REPO --runner fit --host ALIAS [--up N] [--dry-run]` (reef-ci-runners, 2026-12-01): this repo's runner
  units on a Linux runner host, one JSON line (up, busy); with `--up N`, started (lowest instance first, never an exit-3
  failed unit) or stopped (highest first, only a runner whose cgroup holds no `Runner.Worker`, asked on the host every
  2 s for up to 60 s) until N are up; a unit between its containers counts up (deactivating, or waiting out RestartSec);
  a unit whose quadlet has no `WantedBy=` is never started; in a same-count call, a unit down past 7 days is swapped in
  for an idle one (keep-alive). Each move is `[verb, unit, said, ok]`, judged by its `ok`, never by its text (a runner
  named `failed-…` is stopped once). Exit 5 when every runner held a job, 6 when no unit is left to start; refused for a host
  the caller's own overflow list names, and a live `--up` refused under a session or an unattended caller. lighthouse's reef's ci sail runs it; README, "Runner count by load"; the new key
  `wharf/ci-runner-local` names the host's own runner login.

- pr-ready-empty-range (2026-12-18): `pr ready` on a branch holding nothing origin's base lacks no longer dies on
  an IndexError reading the PR title from an empty log. It stops before anything is written with one line: exit 3
  (ALREADY_MERGED) naming the branch's merged pull request where GitHub has one (common.landed_pr), else exit 1
  saying none is found. A knowledge-commit rerun met it after the PR's automerge workflow had merged the branch.
  tests/test_pr.sh has both cases.
- review-vendors (landing half of S4 and S6, 2026-12-18): `/finish`'s `review.md` now checks
  `build-review landing-review <wt> --base origin/<main>` once `covers` says no — running today's review on exit 1
  (default `claude`), committing and pushing a vendor landing review round on exit 0 (dispatching attended, or
  ending the finish record `held` with a `⚠ step 1` G1r stop unattended so the PR line, helm card and lander round
  dispatch it), stopping with the hold on exit 3, and following `covered.md` on exit 4. `covered.md` notes vendor
  landing review credit under `wharf-runs/landing-reviewer`.
  Exit 1 reads as claude only with its `claude:` line (exit 1 without it is a crash: today's review while the key reads `claude`, as before this road, else read as exit 3); exit 3's stop
  names its unblock (a commit that moves the code, answering the standing item, or the key back at `claude`; for a
  crash, fixing build-review); exit 5 (`owed <cli>:`, an unrun round already written for this code) dispatches it
  attended only where the queue lacks it, and unattended writes exit 0's held finish end again, which fires the
  lander's round; exit 2 (`refused:`) is routed.
- model-aliases: the council's Opus arm and the Claude default ask by alias; `review-gate`'s log line gains `opus_served`.
  The quality gate's new hard rule `model-pin` fails a Claude version id asked for in live code or a module's
  `settings/*.json` (a price table's key is a lookup and passes). The agents' and `/todo`'s text names a tier's family without a version.
- runner-work-tmpfs (2026-12-18): a `wharf/ci-runner-host-limits` line may end `,work=<n>g|m` (256m at least, below
  the line's memory); `ci-provider` then writes the runner's quadlet unit with
  `Tmpfs=/runner/actions-runner/_work:rw,exec,nosuid,nodev,size=<n>,mode=1777`, so the job work dir lives in RAM
  inside the container's memory cap and a node's boot disk can shrink. Install and add say the size beside the caps,
  and `--runner check` replays the key as `--tmpfs`. A line without it, and an unlisted host, write the unit as before.
- backlog-flow S2 (2026-12-18): `/finish`'s report, open-items and review words prescribe the `next:` form keel's
  Stop hook now checks (fleet, desk, watch or owner, with what moves it; only an owner's item unchecked; never
  `— ask?`), and "fix here first, then file": a small defect in a file the branch changed is fixed in it, in the
  round's own fix commit (`review.md`, `review-loop.md`, `open-items.md`, `/todo`, `/evacuate`); a seed is carried as
  `next: fleet — <its branch>`; an owner's physical, GUI or third party's step (finish's `live.md`, /todo's
  `**Physical:**` items) is carried as `next: owner — TODO.md [<id>]`. A defect is fixed here only while a round can
  still take it, else filed; a review edge left unfixed where filing is off goes under its own **Not filed** list,
  never the carried one (issue loop S4 keeps it off `TODO.md`). `test_finish.py` renders the template's stopped and refused items in the new form
  and adds the refusals.
- backlog-flow S1 (2026-12-18): `todo-md file` (`modules/wharf/lib/todo_gate.py`) judges findings before any outbox
  write, while the branch and worktree are present, and `todo-md drain` sends pre-judged entries without judging again.
  A small class A finding (`xs` or `s`, `Auto: yes`, `Reversible: yes`) in a file its branch changed is refused with
  exit 5 unless `not_here` names `host <name>`, `landed` or `brief` (written as `Not here: <reason>` below the 9-line
  head so the desk's head and `Related:` readers keep their shapes), reversible by live limit `wharf/fix-here` (`on` by
  default, `off` to lift; `todo-md limit wharf/fix-here`). Where `build-review.json` or `build-review-finish.json`
  exists for the loop, the verifier's class overrides a class B downgrade (exit 5 when fix-here, exit 2 otherwise).
  Newly created issues carry `latent` for class B and `held` for class A outside the small unattended head (`m`/`l`,
  `Auto` not `yes`, or `Reversible` not `yes`). S24's candidate search widens to `expired` closes of the last 30 days,
  and `Seen again` stamps `Seen: <ISO>`, reopens an `expired` close, and restores a `latent` or `expired` bug to its
  own state (takeable class A live, held `held`, class B `latent`). `bug-filings.jsonl` records `not_here` counts by
  reason, own-diff class B, overflow-comment findings, and every exit-5 refusal with its key, branch, resolved path and
  branch tip. The verifier's class is read from the finding's own block: one at its very line whose claim it quotes
  wins from any round, a block within five lines needs three shared words, and a head with no claim quotes nothing. The
  branch `--loop` names comes before the shell's worktree; git's paths keep a trailing space; a root file a Where
  names in passing, without a line, is not its place. A label add on a `Seen again` refused for good drops `expired`
  alone (`latent` and `held` stay), while one a retry may pass keeps `expired` for the retry, and a retry never reopens
  a bug closed at another time than the entry read before its reopen (a person's close since, also where the reopen's
  or the comment's answer was lost). The same key found again on an `expired` close reopens it: its own words at once,
  other words where the judge calls them the same; so do its own words on an open `latent` bug over a day old. A finding filed again renews the `Seen:` time in its one comment, and
  one its loop filed already is never judged again. A line that only numbers a verifier's item is no head; a Where's
  range or list of lines counts whole, and `path:function` names its file. A confidential or guarded repo's rows stay in
  its own git dir (`filings_path`'s `fenced`). The same-defect judge is told which candidates are closed as expired; open title
  hits keep the first slots, the two best expired title hits the next, and other expired closes take what is left. The
  telemetry row is written before the loop record marks its keys counted (on a loop, before each send), and a row that
  does not write leaves its keys uncounted. A refusal's row holds a digest of the branch's change to those files
  (`todo_gate.paths_patch`), which a rebase and a curation keep, so a report can tell a fix from a rewrite. An edit
  refused with a bare HTTP 403 is tried again for a day; an entry held by its own closed bug goes on once a person
  reopens that bug.
- hand-seed-close (2026-12-18): on a branch that is no `bl-bug-` fix, `pr ready` writes one `Lead: <ref> [<key>]`
  line for the seed brief's own bug (its `Issue: <ref> [<key>]` line, or its Task line's `issue [<key>], <issue
  URL>`), which `ops land` closes on the fix's proof; two bugs, a keyless `Issue:` line or no seed writes none, and
  a report's own `Lead:` line never stands, and a `Left:` naming that bug in the report or the commits writes none
  (it stays open). The finish skill's report step says so.

- covers-lines-dropped (2026-12-18): `pr ready` writes a fix's bug lines into the body it readies itself
  (`claim_lines`): every `Covers:`, `Duplicate:` and `Left:` line of the report and the commits of HEAD and
  `<branch>-raw` (its `Left:` lines and keys only), the key form `Covers: issue [<key>]` resolved by the seed
  brief's `Issue:`/`Rider:` lines; each bug once, its newest word, only in the exact shape `ops land` reads, and
  only on a fix branch (`bl-bug-`). The finish skill's curated commits
  and dispatch's prepare prompt keep the key form, which the publish gate's message scan passes.
- `bin/review-gate`: scales `one`, `xhigh`, and `FLOOR_ONE` separately against code and test inserted lines via
  `regatta`'s `hooks/size_split.py` (`1.5x` code, `4x` tests: one reviewer under `150` code and `400` tests by default,
  `xhigh` at `>= 1500` code or `>= 4000` tests; configured `wharf/review-tiers`' `one=N,xhigh=M` scales by the same
  ratios), while leaving `trim`'s `BANDS` on total inserted lines unchanged. Updated `limits`, `README.md`, `finish`
  skill notes (`review.md`, `review-loop.md`), `tests/test_review_gate.sh`, `tests/test_review_lane.py`, and
  `tests/test_floors.py`.
- landing-conflicts S1 (2026-12-16): `/finish`'s `launch.md` now notes that `check --ci --ci-no-merge` starts on a
  moved main unless GitHub reads the PR `DIRTY`, when it fails with `FAILED main moved;` and asks for a rebase. `check.md` says an `ABSENT` line at 11.2's check is a script
  main added after the rebase, never run on the patch before it lands: the report names it as unrun.
- pr-rerun-close S1: `pr rerun <N> [--dry-run]` (`modules/wharf/lib/pr_rerun.py`) reruns failed or timed-out required
  CI jobs once per run across GitHub Actions (`rerun-failed-jobs`), CircleCI (`ci-circleci rerun`, in the project the
  status URL names, `circleci/…` or `gh/<org>/<repo>`, since job numbers are per project; else `CI_LINUX_TARGET`, else
  `.circleci/project-slug`),
  and failed `trigger` runs for `ci/circleci: check-linux` (fresh `trigger` success within 3600 s reads pending).
  Shares `<!-- pr-restack rerun=<key> -->` and an ascending-comment-ID atomic claim plus `run_attempt == 1` re-check
  with `pr restack` and `pr rerun-red` (translating standing refusal exit `3` back to `1` for `pr restack` and
  `pr rerun-red`), fetches PR heads with `--no-tags --refmap=` under bounded git timeouts, re-checks PR state/head
  before claiming, and strictly separates standing refusals (exit `3`) from retryable waits/errors (exit `2`).
  Required contexts read fail closed (exit `2`): a protection API body or `origin/<base>:.github/main-protection.json`
  whose `contexts`/`checks` are not GitHub's shape, or that will not parse (deep nesting included), never shrinks to `check`.
  A claim whose read-back never verifies after its mark posted, and a ci-circleci call that times out before printing
  its rerun, are said on the PR and refused (exit `3`, never a wait the standing mark would turn into "asked already"),
  the timeout as "result unknown", never "refused". A red Actions run someone else reran already (`run_attempt > 1`)
  gets the shared mark with no rerun asked, so autofinish's restack verdict stops counting it as a move.
  `checkpoint.py`'s `ready_undo` deny hint now names `pr rerun <N>` beside `pr restack <N>`, and
  `modules/wharf/bin/ci-circleci` is registered as a gated tool in `.claude/workflow.json` and
  `docs/contract/autofinish.md`.

- `repos --github` reports `ci automerge.yml lacks lander-hold` when either the payload or live label read
  misses the lander's brake. `github-repo --automerge-lander-hold <repo>` repairs recognised gh and curl
  workflows on a local branch from main, retaining comments and checking both reads before committing.
  Confidential or unreadable scope membership, unknown shapes and a failed origin refresh refuse the repair;
  the committed worktree stays local for review and landing. Without an origin remote, local main is the
  base even when a stale origin/main ref remains. Workflows with multiple arming steps are refused,
  including mixed repaired and unrepaired steps. The symlink fixture pins both projects roots to scratch.
  Arming detection is independent of flag order, and the main refresh explicitly updates origin/main
  even when the configured fetch mapping excludes main.
  One layout is accepted, one job and one arming step after at most a home or git config step; a merge through REST or
  before the live read, and a workflow that does not define the names that read uses, are refused; a guarded repo is judged by the core's `repo_name_guard`; one bad repo is refused and the batch goes on.
  `repos --github` says `ci automerge.yml unread (HTTP N)` for a read GitHub did not answer.
  `--dry-run` writes nothing and gives the real run's answer where a repair already stands. A failed repair takes back
  only its own branch and worktree, one cut off midway included.

- `burst_roster.py`'s `DRAIN_MAX` matches lighthouse `burst.py`'s default `drain_max_min` (90 min) so
  draining burst VMs are not treated as expired early while ticks are delayed.

- ci-solid S8 review round: the meter's receipt folds past days and months, a budget closure holds for the UTC day, a pools file that will not write still closes GARM, refused idle deletes and other vendors' sessions are handled, and admission counts only pools that can admit; the desk reads `/metrics` with its own token, bounds and retires outbox lookups, re-reads GARM before an orphan alarm and splits fit windows past 1,000 runs.
- `pr merge` reports an unposted required check as `NOT merged`, with `check --ci --ci-full` as the next action.
  The finish skill distinguishes it from running CI and explains check-linux's legacy protected context name.

- Traps files merge by bullet in tended clones and under `pr restack`, through their own `merge=traps`
  driver; two edits of one rule conflict, and so does a rule one side retired and the other changed.
  Uncertain merges and unpaired rewrites take git's plain merge, never union, and so does a clone
  without the driver: git text-merges an unconfigured driver name. Both line guards still apply.
  Restack proves every changed traps line through the item driver; CI keeps its plain-merge proof and
  runs again after a traps conflict. Branch reaping's merge reads a traps file at hunk level, as it
  reads a keel doc.

- issue-loop S24: before `todo-md file` opens an issue it reads the destination's open bugs of the same repo (those
  whose `Where:` names the finding's file and the title search's hits, ten at most) and asks the core's gate row
  `todo.same` once, before the outbox lock and within 60 s. `same`: a `Seen again` comment on that bug instead of a new
  issue, counted against the loop's cap as a filing and printed with that bug's key to cite; `similar`: an issue of its
  own whose evidence opens `Related: issue [<key>] (#<n>)`; anything that does not read files the finding as before. A
  host record and the candidates' markers keep a re-filing from being judged again; a target closed or gone since
  the judge read it is filed by the next drain. `/todo`, `/finish`, `/evacuate` and `/embark` cite the key a
  `seen again` line names.

- rebase-gap-hook (2026-12-15): `checkpoint.py` judges a linked `claude/*` worktree mid-rebase
  (`rebase-merge/head-name`, `rebase-apply/head-name`) or mid-cherry-pick (`CHERRY_PICK_HEAD` or `sequencer/`
  with `@{-1}` naming a `claude/*` branch no other checkout holds now, attached, rebasing or bisecting)
  as that branch under the same lock, owner and `/move` rules as when attached,
  so `git add`, `git checkout --ours/--theirs`, `git rebase --continue|--abort|--skip` and
  `git cherry-pick --continue|--abort` pass from a session rooted at the primary checkout; a detached HEAD with
  no operation in progress and the primary checkout keep their existing verdicts. `whitelisted()` also folds
  newlines inside quotes the whole command closes before checking `FORBIDDEN_IN_SHAPE_RE`, so a multi-line `-m`
  in `git -C <wt> commit` (or `cd <wt> && git commit`) is judged by `<wt>`; a newline beside an `&&` is
  stripped with its part as before, and one the whole-command fold leaves inside a part (unquoted, or
  behind a quote opened across `&&`) or a newline in the `-C` path itself falls back to the baseline, and
  a command the fold refuses (any unquoted `#`, an unclosed quote, `${…}`, `$[…]`, `$'…'`, `$"…"`, a
  backslash-newline inside double quotes) is judged as before the fold, part by part. With both
  `rebase-apply` and `rebase-merge` present the hook reads `rebase-apply` alone, as git does (an `applying` there
  is an am session, no branch), and a rebased branch another checkout holds reads as stale metadata, no branch;
  sibling metadata that cannot be read reads as no branch, so a moved worktree's and a lock's denials stand.
- issue-loop S23: `/finish` keeps a fix branch's `Covers:`, `Duplicate:` and `Left:` lines in its curated commit
  messages and its report (the pull request's body), where the lander's size cap and the desk read them.
- landing-ci-reds (2026-12-15): `pr rerun-red <N> --head <sha>`, a landing's one rerun of a CI red on its own tip.
  69 unattended landings of 2026-12-01..15 stopped at G1 or G11 on a CI red the branch did not cause, each left for a
  person whose move was one rerun; `pr restack`'s rerun road never took them (a landing's PR is a held draft). The
  verb shares restack's once-a-run marks and its stale rule (a stale red is its exit 3: the landing rebases and checks
  the new tip once), reads a GitHub answer it cannot get as `not now`, never as nothing red, waits until GitHub shows the run reopened, and never
  pushes, labels, merges or reruns CircleCI. The finish skill's `check.md` asks it on a CI red before calling the check
  failed, and waits on a check with no verdict (`INTERRUPTED … by no room`, `PENDING`) instead of stopping at once.
  `pr merge` reads GitHub's own pending words ("is in progress", "is expected") as the `still running` wait, never
  `merge refused`, and an empty refusal says GitHub gave no reason (issue [merge-pending-check]).

- `repos --branches --timing` streams per-stage (`queue`, `fetch`, `open_prs`, `survey`, `closed_prs`, `classify`, `reap`)
  and per-repo timing lines to stderr without altering stdout; fenced repos stay anonymous and omit branch names.
- At the review cap, `/finish` asks reviewers to read each conflict resolution named by `build-review narrow` in full, even when the fix diff shows no change there.
- whole-start-gaps (2026-12-30): `lib/pr_rerun.py` (`pr rerun`, `pr rerun-red`, `pr restack`) counts `check` rerun attempts
  from the first attempt whose job was `check`, not `check (round)`, so a landing check started on attempt 2+ by
  `ghpoll.start_whole` still gets its one flake rerun; removed the unused `unlabeled` branches from `.github/workflows/check.yml`,
  `.github/ci/round.py` and `tests/test_tiers.py` while keeping `test_no_label_starts_a_run` (`tests/test_pr_rerun.sh`,
  `tests/test_restack.sh`, `tests/test_tiers.py`).
- ci-solid S8 fix round: the meter's closure disables every pool that rents by GARM's id (duplicates and a provider move's leftover too) and reports an incomplete one; admission reserves GARM's live enabled capacity beside the file's; the desk's GARM instance and cloud outages keep GitHub alarms and hold unverified recoveries; fresh billing ids take burst's `first_bill` cursor.
- ci-solid S8 review fixes: meter stop markers survive schema reloads; admission reserves 90 minutes of compute, disk and address cost for new jobs, and independent budget closures survive refused/replacement plans. Image inventory includes owned deprecated images and excludes public storage. The desk pings its dedicated yard, retains alarms it cannot verify during GARM outages, reconciles cleared-condition outbox operations, and counts mapped floor runners in weekly fit. It reads GitHub's open-run lists to their last page, whose rows run short of GitHub's own count, and drops an alarm issue moved to another repository.

- ci-solid S8: GARM's minute meter accounts for rented lifetimes and standing image infrastructure, closes rent on budget/read failures through a constrained apply, and preserves busy runners. The CI desk reads complete GitHub snapshots, reports drift and clogs through ask, and pings its own dead-man yard; weekly fit reports pool/id timing and failures with tag advice. Installed timer templates stay unarmed until rollout.

- linux-rest-x64: `.github/ci/linux-fast.json`'s `rest_labels` is `["X64"]` again (the owner, 2026-12-13), so the
  light suites run on the burst VMs and the standing X64 runners, and the ARM64 runners serve the seven heavy suites
  alone instead of queueing them behind light jobs any runner could take. The note says to empty it before the burst
  VMs stop. It changes nothing while `CI_LINUX_ROUTING` is `off`, when every suite, heavy ones included, takes any
  share runner.

- `ci-provider --garm` reads each pool by id for its `extra_specs`: GARM v0.2.2's pool lists leave them out, so every
  plan saw none and updated each rented pool at every apply. test_garm's stub lists pools as v0.2.2 does.
- The knowledge pre-push template accepts creates and updates under `refs/build-review/claude/**`,
  `refs/build-intent/claude/**` and `refs/ship-picks/**`, matching the code template's side refs.
  Lookout refs remain creation-only, main remains fast-forward-only, and deletions stay refused.
  Installed copies refresh through `repos --hooks` (tracked symlink targets take its branch/PR road).

- `scopes`' config-freeze fallback (coding-scope S1's landing review): a registry repo whose trunk is not `main`
  answers from a ref whose own workflow.json names it the trunk (never HEAD's tip), else HEAD's policy, instead
  of refusing every write; git's mount-point "not a git repository" counts as a non-repository, a dangling
  gitlink's does not.
- Overflow ticks honor lighthouse's burst roster: sleeping VMs get no ssh, draining hosts start no units and
  stop every unit up but one GitHub reads busy (offline, unlisted, in systemd's restart loop, unregistered, or
  another repo's, read in that repo's list), after a busy reread. Unreachable burst hosts no longer freeze other overflow hosts,
  and their runners remain excluded from primaries even with an absent or stale roster.
  Every repo's tick skips a sleeping burst host its overflow list names; only burst's own repo adds the
  unlisted ones.
  burst.json's own repo's live tick publishes `ci-overflow-reading.json` in `--overflow reading`'s shape, for
  burst's tick, with the unit states of each burst host it read (`burst_units`) and its folder key (`repo`): burst
  stops a drained VM once they read none running. It reads, drains and publishes the burst hosts on every road,
  the switch off, a hosted share and no overflow host named included; another repo's tick never replaces the file.
  With the switch off it says "no overflow judged; the burst hosts below" rather than "nothing moved", and starts
  this repo's units a drain stopped on a burst host the roster reads awake again (a drain a queue called off).

- ci-churn (2026-12-13): `pr carry-paths <before> <after> [--base REF]` lists the paths whose patch differs between
  two heads, each against its own fork (carry_verdict's per-file test, list files counted, main's commits aside), for
  check-linux.yml's round road; its round planner, `.github/ci/round.py`, gets its cases in `tests/test_round.py`
  (the tools shard). Linux PR CI spent 2,754 suite-hours in two days, a build's every round running the whole patch's
  scope (docs/ci-churn-2026-12-13.md).

- Finish stops commit irreversible owner questions in temporary Course docs with source links;
  the stop and WAITING line carry the page handover or a named Course failure. Curation folds
  acted-on owner answers into their durable sources and removes each temporary ask before landing.
  The finish spine keeps that curation instruction within its 16 KiB reattachment limit.
  Lima fallback fixtures allow 60 seconds for their local digest and archive processes on a busy runner,
  retaining the existing pin, replacement and download assertions.

- finish-read-late: `/finish`'s spine opens a step's file when the run reaches that step, never ahead, one Read per
  file. It said "read it now" of each, and the first run on the spine opened eight of them by its sixth turn (four
  twice, a `cat` of two being cut at the Bash output cap), so it loaded nearly as much text as before the split.
  `check-road.md` and `review.md` are read when the check and the review start, after the road's rebase (11.1, or
  `local.md`'s); `live.md`'s step 1 part and the vault's `pr route` come before step 2.

- keel-answer-shapes S6: added the settled `Pick one, or pick any` authoring rule (the five tests for `Pick: any`
  above `Reversible:`, recommended sets as `A + C` or `none`, never `"all"`, conditionals and sequences kept pick-one)
  to the shared architect body in `agents/architect.md`, `agents/sr-architect.md`, `agents/principal-architect.md`
  and sextant's `agents/sounder.md`, with assertions in `tests/test_agents.sh`.

- `test_checkpoint` uses a short synthetic home in its pure-text overrule case, so a long temporary path
  cannot truncate the diagnostic before the mark name and fail the reason assertion. The hook is unchanged.

- ci-ask-pin: `pr ask-ci` and `pr merge --board`'s pending-check ask now pin `ci-asked` to the asked head SHA in the
  PR body (`<!-- ci-asked: <sha> -->`), leaving owner text and unmarked holds unclaimed, skipping body rewrites when
  already pinned to `HEAD` (trailing newline or CRLF included), and bouncing `ci-asked` when an older head's pin is
  replaced on a head already on origin (leaving an ask already pinned to `HEAD` undisturbed); `pr ready` strips any
  pin line from curated bodies before `with_claims`. `check-linux.yml`'s `labels_held_unasked` reads live labels and
  body from `/pulls/$PR` (failing open on unread/malformed replies and unpinned `ci-asked`) and skips held pushes
  whose body pin names another head with `waits=true` (leaving the asked head's run uncancelled, gated on
  `pin_asker_on_base` for 3 h on `origin/$BASE`); unheld PRs and carrying rebases/merges keep today's road.
  A bounce takes `ci-asked` off before it writes the pin, so a failure partway never leaves HEAD's pin under a
  label that fired nothing. An unasked synchronize the pin skips still reaches the carry, so a rebase, a merge-main
  or a doc-only checkpoint waits on the asked head's run or keeps its green as under S13 (never a share or a
  round), and a `labeled` event for `ci-asked` itself is an ask whatever pin the body still holds (a hand re-add
  after a hand removal). The pin helpers read lines as the trigger's jq does (split on `\n`, one trailing `\r`
  dropped) and return a body holding no pin unchanged, so `pr ready` never rewrites a curated report's separators.
  Regressions in `test_ci_provider.sh` (`--check-linux`) and `test_pr.sh`.

- todo-md-stream: `todo-md lint --base` and `check-id` read TODO.md's history line by line instead of holding it whole.
  This repo's had grown to 2.5 GB in memory, so a CI runner with less killed the lint (exit 137, no output) and the
  core's suite went red on branches that never touched the list.
- The finish rule names shakedown's two synthetic skiff seeds as carriers of the standing automatic-merge grant.

- `scopes` refuses Git discovery errors when checking the config freeze, with or without atlas;
  a carry exemption cannot bypass an unreadable policy. Only a confirmed non-repository uses local policy.
- The finish skill's principal step quotes a vendor principal build's pre-mortem and Receipt from its run record's
  `last_answer` (`vendor-builds.jsonl`, beside build-review's log): a Neon xhigh principal-worker build leaves no
  Claude transcript for the bundle, so the step said "no pre-mortem or Receipt recorded" (principal-draw's landing
  review).
  The row must name this repository, the principal-worker class and the hand-over tip; failing such a row on this
  host (a claimed hand-over imports it), it quotes the `> ` block the vendor's prepared commit carries, which step 8
  copies to its scratch record before its first rebuild (kept off main), or a re-landing reads under `-raw`'s reflog.
  A preparation holding that block is never kept as it is: it takes step 8's rebuild, or the builder's answer would
  land on main and the publish would replay it.

- finish-spine-5k: `/finish`'s SKILL.md is the spine, 15,991 bytes (from 41,844), under the 5,000 tokens Claude Code
  attaches again after a compaction: every step in run order with its gates and commands in short, the two DONE lines,
  the report template and preflight. Each step's whole text moved verbatim to `check-road.md` (step 1), `wrap-up.md`
  (2–5), `curate.md` (6–9), `report.md` (10) and `launch.md` (11); `--here` to `here.md`, the waiting line and its
  gate to `closing.md`, `/finish <branch>` and `--merge` to `other-branch.md`, the tools paragraph to `no-home.md`.
  The review agents write their own reports: review.md (and review-loop.md's verifier) names a report path in the
  session's scratch folder in each brief, the agent writes it with one heredoc and hands back one line, so a report enters the
  session once, at `review-gate merge`, not twice; each path is removed before its
  spawn and named per round, and a hand-back whose first line says the write failed and that carries the report is written over the file, else a non-empty file stands, else (file missing or empty) a hand-back holding a report is written there, else the review is run again with no path and its final message written there: a one-line hand-back, an error or an empty reply is never a report; the agent picks a heredoc delimiter no report line equals. `agents/reviewer.md`, `reviewer-high.md` and `code-reviewer.md` allow that one write (and, for the two reviewers, scratch probes), nothing else.

- finish-two-phase S3: `pr merge --verdict [--head SHA]` re-judges an ended finish run's `autofinish.json` record under
  its `CLAUDE_CODE_SESSION_ID` (`held_launch` and `refuse_sweep_gate` fail closed on missing/mismatched records,
  drafts, `hold`/`lander-hold` labels and head mismatches), so `autofinish-run lander verdict`'s unarmed-green merge
  cannot bypass a held launch or a lowered mode.
  `pr carry --restack` is restack's own proof of the patch (no regatta#1319 module overlap, keel's derived Status
  lines aside), exit 2 where git cannot answer, so the verdict road follows restack's push rather than clearing it. The
  DIRTY road's `pushed=` mark now goes before the push (it names what restack settled: list-merge, keel, git), so a
  tip whose restack was tried already is not tried again (never a comment a tick); a push that fails after the mark is
  said on the PR (`unpushed-from=`), which buys the tip one more try (`from-again=`), and a second failure closes it. A
  comments list that does not read waits (exit 2); `pr stuck` leaves a tried head `dirty`, so the lander tick raises
  it rather than passing it over as `restack`, but reads a failure said, or a mark younger than 10 min (a push that may
  be landing from another host), as restack's still. `pr stuck` asks the refinish road for a head the verdict record
  followed from the stopped run's own tip, or from its own hand-over (the record's session, its push unconfirmed).
  `pr merge` refuses an option it does not know; pr's usage names `--verdict`, `--head` and `carry --restack`.
- The shard coverage regression expects `test_sync_worktrees.py` as the final tools test,
  matching the runner order while verifying that an earlier failure preserves a failing exit.
- ci-solid S13: a waiting Linux status records the creating trigger's run ID before the carry text. Gather
  reads and reruns that exact run, validating its head, workflow and PR, instead of selecting a newer label event.
  Cancelled CI triggers remain recoverable; a legacy wait without an ID uses the existing failure fallback.
  `tests/test_ci_provider.sh --check-linux` runs the trigger, gather and supersede fixtures independently.

- `pr carry` (CI's carry of an old head's green) runs the check when main changed, since the old head's fork, a
  module the patch's suites reach: the same module, one that declares it or one it declares (plugin.json, followed
  through), or, beside any module, `.github/`, `.claude-plugin/` or a file outside modules/ a module names (a script
  under docs/ a suite runs). The two changes never ran together, and a test main
  added can fail on the patch's code with every line of the patch the same (regatta#1319: a keel.sh case main added
  carried green over the keel change that broke it). TODO.md and CHANGELOG.md stay aside on both sides, and a path
  outside those still carries by its own lines. `pr restack` still pushes such a PR (its proof passes no `apart`),
  so most restacked pushes now run the scoped share: a module CHANGELOG conflict mostly comes with code beside it.

- ci-solid S7: offline `--garm image POOL` contexts reuse the existing runner/tool/seed caches for
  native Incus and GCE images, a JIT install template removes sudo, and GCE powers off after 75 minutes.
  Added the fixed host's root fallback/weekly keepalive timer, with Incus quota reservations, boot permits,
  stopped-guest cleanup, complete-read checks and recovery distinguished from surviving listeners. The
  GCP Spot patch (`provisioning_model`, zonal and regional inserts) applies to v0.1.6 and passes upstream's Go
  suite with its own cases; its fork release and the active pin are ci-solid's S14, by hand (D8 A).
  The floor's recovery latch expires five minutes past the last new listener, and a drifting registration
  refuses only its own start; a failed install step reports `failed` to GARM and powers the guest off; the
  bake prunes root's dangling images, refuses an Incus VM provider, and reads `/etc/garm-images.env` for GCE only.
  The install template's callbacks after the listener starts are best-effort; GCE bakes wait for their shared
  builder; the floor stops a unit five minutes active and not online, and keeps a guest Incus will not delete.
  GARM's guests carry the egress fence today's runners have (`garm-fence.nft`), and their runner login is in no
  group; `--garm image` refuses a checkout the pools file does not serve, and `image.sh` a folder root does not own.
  One broken floor unit no longer holds back the others' starts or keepalives; a unit's stop re-reads GitHub
  first; the recovery latch counts each new listener once and outlives the floor's own stops.

- The pre-push template allows creates and updates under `refs/ship-picks/*` for
  `dispatch --ship`'s kept picks. Deletions and sibling namespaces remain refused;
  installed copies refresh through `repos --hooks`.

- ci-solid S5's fix round: render writes a GCP provider's absent `external_ip_access` as `true`, the one
  address a VM the quota rows count (the provider's own default is false); a host's class must match its
  provider's kind (fixed and slow Incus, rented GCP); R6, the quota rows and `min_idle` judge enabled pools
  only; wrongly typed names are problem lines, never a traceback; an odd fixed max drains to R20's half; a
  drain keeps the pools file's mode. An Incus URL's boundary is its canonical hostname. Six regressions.
  The second review's: R2 fetches origin's default branch before reading it (exit 3 when unreached); the bare
  lane stays routed beside `rest_labels`; an Incus provider needs a socket or an https url with its client
  certificate; drains take a lock; GARM's omitted max of 0 reads as 0; render writes TOML-legal characters; a
  cut-short error body is an API error; `--garm drain` without its pool says so. Eight regressions.
  The landing's review: a non-UTF-8 `linux-capabilities` in the checkout is unread (exit 3), never an empty
  vocabulary; a drain judges its own pool's change alone, so a refusal elsewhere in the file or an unread
  origin never blocks lowering a max; an unknown pool key is refused (a note's key starts with `_`). Three
  regressions.

- The shared core finder retains `REGATTA_HOME` pointing at an installed core and ignores malformed plugin rows without losing later valid installs. Newer suites use the shared helpers while keeping their output variants.

- Worktree rescue recognizes short and qualified pull refspecs (`origin refs/heads/<branch>`),
  including their optional `+` prefix, in reflog subjects, preventing recreation of a deleted
  branch. Regressions exercise actual pulls with all four forms, remote deletion, pruning
  and refusal to rescue.

- On a pre-S2 core, `review-gate` reads the bundled launcher source itself so the launcher repo keeps both
  top-tier reviews. An absent optional source leaves planning available; a selected unreadable source or an
  ambiguous source refuses planning instead of silently dropping its gates.

- Worktree rescue judges every local holder of a never-pushed tip: an empty agent worktree made at
  that tip no longer hides the parent's work, any holder that will not push it is said with a ⚠
  at each start, and the worktree's own HEAD log counts as an origin tie (a rebase onto
  `origin/<branch>` writes it there alone). A D5 mark on a worktree proved on main stays until the
  worktree goes, so removing it no longer restarts the 7-day grace. Deleted paths no longer count
  toward the 500-path "changed within 2 h" cap. `--worktrees` walks every worktree under its own
  bound, `CLAUDE_TEND_DRY_BUDGET` (480 s, below bin/tend's 600 s), ending "out of time at X; the
  rest unchecked".

- Worktree rescue recognizes origin's same branch with revision suffixes (`^0`, `~0`,
  `@{0}`) in its reflog, so resetting to that tip cannot recreate a branch origin deleted.
  Regression cases exercise the actual reset, deletion and rescue pass; the non-UTF-8
  reflog case keeps its original bytes through the full pass.

- ci-solid S5: GARM's checkout routing and capability reads now fail unread (exit 3) on file errors,
  preventing apply or drift from silently dropping a capability. Capacity checks also reject different
  provider names sharing an Incus host (its hostname, any case, port or trailing dot) or GCP project. Regressions cover both unread files with real
  base reads, and duplicate fixed/rented allowances, while replacement fixtures use distinct endpoints.

- ci-solid S5: runner drift checks every actual routing row, including the bare light lane, so extra
  declared `share_labels` cannot hide unlisted production runners. Unread routing exits 3. Regressions
  cover bare and heavy jobs, extra declared labels, unrelated control runners and a failed routing read.

- ci-solid S5's latest confirmed fixes: a disabled replacement's enable and max update precede old-carrier
  removals; canary isolation retains bare routing rows through the real routing helper; plan/apply/drift
  reconcile `os_type` to Linux. Three regressions cover failed enables, bare-lane canaries and Windows drift.
  The provider-move case uses a unique provider so duplicate-host validation cannot mask the intended refusal.

- ci-solid S5's confirmed follow-up findings: flavor changes wait for resident runners to leave;
  capability additions precede max reductions and old-carrier removals; drain includes the live maximum
  in its halfway baseline. Canaries are checked against actual routing, and each provider maps to one
  host capacity boundary. Eight API regressions cover sequential growth, failed updates, unapplied file
  reductions, unread live maxima, canary matching and duplicate host mappings.

- council-papers-walled (2026-12-28): a `council` run that reads a confidential scope on its allowlist keeps its run dir and
  ledger in the scope's own scratch folder, behind the secrets guard's wall, and every verb refuses a caller outside the scope
  before anything is written, naming no scope. New `council wall` asks that alone. `redo` and `examine` refuse such a run whose
  papers lie elsewhere; a run no arm of which the allowlist names is refused before its brief is written. Open runs are unchanged.
  Update wharf-runs with it: beside an older one such a run's Codex arm is refused, since its reply would lie in the open.
- The finish skill's SKILL.md drops from 104,604 bytes to 41,531 (finish-diet, 2026-12-09): it loads whole at
  every `/finish`, every unattended landing and again after compaction, so the branch-only text moved, as written, into
  files beside it (`unattended.md`, `review.md`, `review-loop.md`, `stops.md`, `other-mac.md` and 22 more), each named
  at its branch point by one line that says when it applies and to read it in full. The spine, every gate and stop,
  the closing lines, the report template and its preflight stay in SKILL.md; the reasons a run never acts on gather in
  `about.md`. The tests that read the skill's prose read the folder.

- `quality` raises only the `shellcheck` child's `/proc/self/oom_score_adj` to `1000` before `exec` on Linux
  (ignoring write failures; macOS unchanged; using `/bin/sh` + `exec` rather than `preexec_fn` inside the thread
  pool), so a runner's OOM kill during extended analysis targets `shellcheck` rather than its caller and triggers the
  existing `--extended-analysis=false` fallback (`tests/test_quality.sh`, issue [quality-oom-takes-caller]).
- `scopes` keeps fallback freeze-policy read errors separate from an active freeze, so a carry exemption
  cannot clear unreadable policy; interactive `configure` rechecks the freeze immediately before saving.
- Invitation acceptance's hourly stamp is checked and touched under a nonblocking lock, so simultaneous
  session starts launch only one pass. A backwards clock step keeps that pass's stamp current.

- `ci-provider` reads optional `wharf/ci-runner-host-limits` policies per runner SSH alias for
  unit ceilings and container CPU/memory caps. Dedicated hosts can exceed their physical-core
  count while installed memory, the 2 GB RAM reserve and parent-host R6 checks still apply.
  Install, add, provisioning and recommendations share the policy; malformed or duplicate
  entries refuse. Hosts without a policy and the global defaults keep their existing limits.

- `pr stuck` reads `.github/main-protection.json` and `.github/workflows/automerge.yml` once a pass from
  one commit of `origin/<base>`, through the repository's own git dir (a separate git dir included), never the primary
  checkout's working tree. An absent protection file means no required checks, where it used to exit 2 (such a
  repo's DIRTY and orphan rows are now judged, raised and offered refinish as anywhere else); an
  absent `automerge.yml` makes an unarmed PR report that there is nothing to rerun (not raised), with no
  Actions call. `automerge.yml` without a protection file still exits 2: a rerun there would arm a PR GitHub
  merges red at once. A failed read is never an absent file: non-directory ancestors, linked protection or
  workflow paths, unreadable metadata, malformed refs and an origin whose base was never fetched fail closed,
  while a sibling name that is not UTF-8 and a linked `refs` folder read as git reads them. Only non-Git
  fixtures, empty `.git` fixtures and repositories without an origin fall back to local files.

- Split Linux CI into `wharf-checkpoint`, `wharf-review` and `wharf-tools`: the sequential whole exceeded
  the 60-minute step. `tests/check.sh --list-shards` exposes a checked partition; `--shard NAME` runs one
  group, and a plain invocation keeps the full suite in its original order. Both CI matrices and heavy-lane
  routing use the new ids. Offline regressions check full coverage, selectors and failure propagation;
  the timeout and every existing suite remain unchanged.
- ci-solid S5's confirmed landing findings: apply checks transition capacity against R6 and quota rows,
  counting old enabled pools at max and disabled pools' resident runners, and splits mixed label edits so
  replacement creates precede label removals. Drain refuses pending non-capacity changes before writing and
  refuses symlinked pools files; drift requires every configured tag and ignores extra labels only by their
  `read-only` type, rather than their name. The GARM API suite covers replacements that fail or wait for room,
  pending drain edits, symlinks and missing default-named custom labels.

- ci-solid S13's fix-round regression uses distinct trigger times and both API row orders: skipped label events
  preserve a fresh trigger's pending wait, a real failure, the expired-success cutoff and a queued rerun.

- quality's trap-bullet rule reads the Traps where they now live (traps-scoped, 2026-12-08): a bullet added to a
  `.claude/rules/traps-*.md` file is held to `rule:` or `prose:` as one under AGENTS.md's Traps was, a bullet moved
  between AGENTS.md and those files is no new trap, and once AGENTS.md's Traps is their index a bullet added there
  fails, naming the files. The reviewer agents read every rule file whose `paths:` cover their slice.

- `repos --accept` runs `accept_invitations` alone (no clones, no trust, no status listing), quiet when the token is
  not `repos.json`'s `machine_account` and exiting 0 when there is nothing to do; expired invitations are skipped and
  login/slug comparisons are case-insensitive (invite-accept-auto, 2026-12-07). `sync.py` runs it detached and bounded
  at session start at most once an hour per host (stamped at `wharf/.invites-checked` in the config dir;
  `REGATTA_ACCEPT_INVITES=inline` runs in place, any other non-empty value or `CLAUDE_HOOK_NO_GITHUB` skips it).
  `github-repo` and `repos --github` now note that acceptance is automatic via `sync.py` and `node-up` rather than a
  hand `repos --clone` step. The README lists `--accept`, its invitation rules, automatic callers, hourly stamp
  and session-start opt-out.

- The pre-push template's A2 door admits main only on the judge's word: `main_push.py` prints the one line `admit`
  on its admitting exit 0, and the hook passes main only on exit 0 with exactly that line. An exit 0 alone, as from
  an empty, truncated or half-refactored judge file (python3 runs an empty file and exits 0), was read as admit,
  against the header's "any doubt is refused" (class B, from a project's build review of its copy; reached only from
  Desktop's local agent mode or a plain terminal, as checkpoint blocks the CLI's push). test_forge's stub-judge cases
  cover an empty file, a silent exit 0, another word or a second line, and the word with a refusing exit. Installed
  copies refresh with `repos --hooks` once this is on main.
  The comparison preserves trailing newlines too: extra blank lines and a missing line terminator refuse,
  with regression cases for both shapes.

- code-quality S6: promoted `pasted-helper` from WARN to FAIL in `qualitylib.py` (exempting `modules/regatta/tests/lib/suite.sh` itself), unified `lib/core_path.py` to the core's canonical `templates/find_core.py` (using `find_hooks()` in `install.sh`), and migrated identical test suites to `suite.sh`.
- quality's trap rule closes four edges (traps-followups, 2026-12-09): AGENTS.md's Traps counts as the index when the
  base's or HEAD's names the trap files or the base holds one, so deleting the rows opens no way back to bullets; a new
  `.md` under `.claude/rules/` that is no top-level `traps-*.md` fails where the repo keeps its traps in files (one
  pattern, shared with usage-report, stays); a trap file with no closed frontmatter naming a non-empty `paths:`
  (`[]`, `""`, `null`, `~` and blank quoted values name none, and `paths:"x"`, with no space, is no key; a duplicate
  key, a value led by a YAML indicator (a block scalar, an anchor, an alias, a tag, a mapping), a `- ` item on the
  key's line, a boolean or a number, and a quote or flow list left open on its line fail; YAML comments are
  read as comments; a blank line ends it) or no row in
  the Traps index fails, and so does an index row naming no file; an unclosed frontmatter fails, its paths' items are
  no bullets and the bullets past it are read. A tree the rule cannot list fails rather than passes. A mechanism-free
  bullet under the index prints one FAIL, not two.

- `bin/review-gate` (logbook #1019): `gated_path` lists changed files with `-z` and clarifies its pricing-fallback
  contract; `_log` resolves a bare branch `--base` once to `origin/<base>` (never prefixing `HEAD` or revspecs) for
  `diff`, `band`, and `finish_audit`; `finish_audit` and `skipped` bound `build-review covers` at 60 s and refuse
  `REVIEW_GATE_COVERS` for unattended callers; `finish_audit` matches the exact uncommitted-changes prefix and keeps the
  first non-`None` verdict in `<git-dir>/claude/finish-audit.json` so fix commits do not flip round 2's audit stamp;
  finish merge and `skipped` lines stamp `wharf-runs/landing-audit` and `wharf-runs/landing-road` in `dials` when
  `wharf-runs` is installed.

- `bin/scopes` (`set` and interactive `configure`, coding-scope S1): refuses while the registry repo's config freeze is
  active (via atlas's `layer-check --config-frozen`, or base `.claude/workflow.json`'s `config_freeze` when atlas is
  absent), admitting only an attended caller passing `--config-freeze-exempt s10-carry` (or
  `REGATTA_CONFIG_FREEZE_EXEMPT=s10-carry`).
- `pr ready` keeps every head a finish readied for its PR in the run's state (`ready_heads`, beside `ready_head`), and
  `pr restack`'s dirty-road comment names the head it rebased from (`<!-- pr-restack from=… -->`, as the red road's
  `red-from` does): the receipts the queue's landed road reads, so a landing that fixes itself or is restacked ends
  landed, not parked "head moved" (logbook #1746).
- The architect family leaves prototype publication to the parent: deploy the folder to spacesheep where
  keel would mirror the doc (a confidential scope's to its Team, a vault's kept local) and hand over its link,
  never a claude.ai Artifact. The agents' own no-publish limit stays in force.

- `finish-stuck-rebase` stores a rebase's autostash (`rebase-merge/autostash`, which atlas's `vault_commit` now
  leaves inside an interrupted `rebase --autostash`) in the stash before it removes the rebase state, and names
  the entry; its two hand-over messages say the same. Removing the state alone dropped the set-aside records to an
  unreachable commit, where `rebase --quit` would have stored it.
  A rebase folder holding the autostash alone (a rebase that never started) is cleared the same way, where it
  refused "the rebase is not of main".
  There it says the tree still holds the change (the entry is a copy to drop, not one to apply), judged with the
  entry's paths read literally (a name starting `:` is no pathspec magic), and a store that fails after main moved
  says so and names the two steps left, never an abort.
- `.github/ci/linux-fast.json`'s `rest_labels` was `["X64"]` from 2026-12-08, so the ARM64 runners served only the
  heavy suites while the burst VMs carried the light ones, and is `[]` again since 2026-12-09, when they stopped: the
  light suites run on any share runner. Set it to `["X64"]` only while they are up (ci-solid S4). test_linux_routing
  and wharf-runs' check cases read the committed value, so either passes.

- coding-scope S2: `review-gate`'s `launcher_repo()` reads the launcher repo from `common.launcher_repo()` (the compiled
  path in wharf-runs' `claude-host.c`), never from `wharf-runs/launcher-bin` or `overlay_root()`, so a flipped overlay
  marker or config-table edit cannot move `LAUNCHER_GATES` off the layer repo.

- ci-solid S5: GARM's pools from one file. `ci-provider --garm render|plan|apply|drift|drain` reads the config dir's
  `wharf/ci-pools.json` (`lib/garm.py`): render writes GARM's and its providers' config, secrets by reference;
  apply writes GARM's pools over its API and refuses R2 (a routed capability with no fixed carrier), R6, a rented
  max past a quota row and a min-idle off a fixed host; drift reads GARM and GitHub's runners against the file;
  drain halves a pool's max in the file and applies it, never past half of a fixed pool beside a queued share job
  (R20). R6's arithmetic is runner_add's `r6_fit`, shared with `--runner add`. GARM v0.2.2 and both providers
  v0.1.6 are pinned in `settings/tools.json`'s `garm` section. Cases against a stub GARM API in `tests/test_garm.py`.
  A `canary` pool carries a label no check asks and no share job; Incus providers render containers unless told;
  drift leaves GitHub's own labels aside; every unread read exits 3 (the build review's round 1). Apply writes what
  adds carriage first, R20 counts the jobs the drained pool would take, R6 sums each pool at its own size, and a
  drain never overwrites a file changed meanwhile (round 2).
  The GARM HTTP stub now runs over byte streams through Python's HTTP handler and response parser, so all its
  cases, including a truncated response, run without permission to open a listening socket.

- council's Claude arm is bounded at 7,200 s (was 1,800 s): a Fable `xhigh` arm was cut with no paper. The Codex
  arm keeps harness's 1,800 s ceiling.

- `ci-solid` S13 (`ci-linux-scope` S5): added `pr ask-ci` to label an open PR `ci-asked` without touching `hold` or
  the body (quiet no-op when no PR exists yet), updated `/finish` step 11.2 to call it before pushing, updated
  `pr ready` to remove `ci-asked` before lifting `hold` or `lander-hold`, updated `pr restack` to spare `lander-hold`
  PRs beside `hold`, and updated `automerge.yml` (repo and template) to skip `ci-asked` label events and isolate them
  in their own `-asked` concurrency group (covered in `test_pr.sh`, `test_restack.sh` and `test_ci_provider.sh`).
  `pr merge --board` judges each required check individually (so a failure takes precedence over an earlier pending
  check) and adds `ci-asked` on a held PR only when `ci/circleci: check-linux` itself is required, pending, and
  unposted (a label event runs the skipped head), instead of refusing every press or re-triggering on a failed or
  already-posted head (the build review's fix).
  check-linux.yml skips a held push only once the base's check_ci.py has carried the asker for 3 h (`origin/$BASE`,
  a failed read runs): a host's askers run from its main checkout, and a process started before the landing keeps
  the code it loaded, so before that every held push runs as it did. `pr stuck` passes over a skipped `trigger` run
  (a label event the job's `if` passed over) when check-linux is absent, rather than reading it as a red.

- `test_review_gate.sh` and `test_checkpoint.sh` copy the caller's config dir without `wharf/transcripts/`, the
  transcript mirror's pull on the dream host, links kept as links (mirror-on; TODO.md [transcript-mirror-live] item 0).

- `hooks/sync.py` (`tend_worktrees`, `remove_unpushed`, `commit_left`, `push_left`): rescues clean
  unattended never-pushed `claude/*` worktrees whose commits cannot be proved on main (and are not
  merged on GitHub, moved, `-raw`, or touched within 2 h) with one push through `checkpoint.py`'s
  push path and WIP PR (`--worktrees` prints `push`, leaving `sync-unpushed` marked `rescue` on
  failure, judged again in full at a start once it is 2 h idle; a rescued branch may then land through
  autofinish's gates like any pushed one), only for a tip no other ref holds and no record names,
  whose reflog shows it was made here and never names `origin/<name>`, and, on GitHub, once a read
  names no PR from it (a local holder that will not push is said with a ⚠ each start); persists
  a per-repo worktree cursor (`claude/worktree-cursor`) so budgeted passes resume after the last
  tended worktree and wrap round while `--worktrees` stays a whole walk; refuses D5 checkpoints
  whose staged change deletes more than half of HEAD's tracked tree without committing (saying once
  per start that the worktree lost its files); and settles a non-fast-forward push rejection whose
  PR GitHub closed or merged once with the PR instead of retrying every start.

- ci-solid S3: `.github/ci/linux-routing.py` now checks non-architecture routing labels against `.github/ci/linux-capabilities`
  (`linux-heavy`, added to `.helloworld/allowlist.txt`), emits a matrix `include` row for every requested id (bare share lane
  included, so `include` is never empty), honours `CI_LINUX_ROUTING=off` with no policy commit, and warns while falling back to
  the bare share lane (exit 0) on any broken/missing file, unknown capability or unreadable input (R1, R4, R19).
  `.github/workflows/check-linux.yml` reads policy, capabilities, base ids and the routing helper from `origin/$BASE` while
  keeping head suite ids schedulable; `.github/workflows/check.yml`'s `nightly-plan` passes `CI_LINUX_ROUTING` and stays
  non-failing on routing. Today's `.github/ci/linux-fast.json` policy stays unchanged until S9.
  `ci-provider` narrows matrix-led `runs-on` scans in `literal_runs_on` to that job's `strategy.matrix` (so comments outside
  the matrix no longer block `--runner caps` or `--runner install`), protects active `linux-fast.json` capabilities in `caps`
  (an unreadable `.github/ci` folder, or a dangling or looping link on the way to the policy, refuses rather than reading as absent),
  and checks every routed label set (`lane+labels` and `lane+rest_labels`) in `ShareCtx.left` (issue [heavy-routing-left] 1, 4).
- one-sandbox S9: updated `README.md` with the exact S1 probe lines keeping Claude and Antigravity on the seatbelt
  and documenting `council`'s `hooks/vendorbox.py` box routing (`vendorbox_lint.py`).

- ships-default S2: `list-merge install` writes the clone's `info/attributes` (`TODO.md` and `CHANGELOG.md` as
  `merge=union`, `docs/**/*.md` as `merge=keel`), never writing a path committed `.gitattributes` already sets and never
  writing `.helloworld/allowlist.txt`: every tracked path a pattern matches is judged against the committed files on
  its folders, a root rule aimed at a sub-path included, at HEAD and on origin's main (the file is the clone's,
  shared by its worktrees: only main's rule drops a line it wrote). Its lines go above an owner's own, so an owner's
  narrower rule keeps its paths.
  The file is read and written as bytes through a rename, an owner's lines kept as written. `--check` names a clone
  without them; a committed file that does not read writes nothing, and `--force` wins over a broader rule of the
  owner's too. `todo-md` reads past these lines: the union line it asks for is the committed one. `--union-only` leaves `docs/**/*.md` alone, and `--check --union-only` (pr restack's probe) asks the
  driver alone.

- `review-gate`'s path rule reads the base's `in_place` and, in the launcher's repo, its own files (LAUNCHER_GATES)
  beside `autofinish_exclude` and `review_xhigh`: since no road holds those paths, their review is the top tier at any size.
  An entry spelled `./x` or `/x` names `x`, as autofinish's repo_config reads it; a repo with no workflow.json of its
  own reads its registry entry; and an `in_place` path keeps the full lane with the code reviewer.
- queue-no-eat S8: `pr ready` freezes the PR and checked head in the owning finish session's protected state
  before leaving draft. A mismatched head or failed receipt write refuses readiness; the queue can detect a
  later head change even in the same finish session.

- Runner-add's landing review, after the owner's one more cap (2026-12-06): `--runner install` indexes the caps
  row it resolved, so an instance listed through its base or host no longer crashes; a reinstall adds no unit and
  is refused on a host past R6 only where it raises the memory charge, while a fresh name beside an uncapped unit
  is refused; a parent's bound counts every guest recorded under it; another account's linked dotfiles no longer
  refuse the inventory unless they hold runner files; an add raises slots to its highest instance number and
  refuses a base name listed with no capabilities; ci-provider takes no abbreviated flag; the token guard reads a
  multi-line commit message or PR body as one word, not its lines as commands. Its second round: `--new mac`
  and `--new linux` count a parent's other guests before provisioning, and a Linux parent's own runners count
  toward it (one route per machine: `--parent` refuses a host another route reads); a re-provision keeps its
  recorded parent; the inventory on an admin route selects the runner login's home; the ssh config is replaced
  whole, never truncated first; a caps row is the runner's name or its base, never its host's, since `--runner
  caps` reads GitHub's list, which names no host (round 3's host fallback is withdrawn).
  Its narrow round: a Linux parent's own runners count at a guest's bound whether the parent has no route
  (read directly) or an `--admin` route by another name; `--new linux` takes a parent any route on that machine
  recorded, counts the machine once, and its VM hint names `--new linux <alias> --parent`.
- Runner-add's landing review, round 2: guest provisioning writes `ci`'s key as `ci` and refuses a link or a
  foreign owner in its home; cifence takes the fleet fence's `ci_out` chain (loopback, the host's own addresses,
  DNS to its resolvers); `--runner add` refuses an unattended caller; `--admin` and `--parent` without a count
  record only, and `--admin` must reach the same machine; `--new linux` judges a VM's parent before provisioning
  and takes `--parent`, and `--new mac` refuses a stopped VM; a reservation holds the default cap's room and an
  uncapped unit refuses all but its own reinstall; `--labels` on an add may hold only automatic labels; the probe
  survives a host without `free` or `lscpu`; a negative count, a non-UTF-8 slots file and a provisioning timeout
  are refusals, never a skip or a traceback; the token guard reads lines after a `<<` in a comment, a string or a
  hyphenated delimiter, and a remove-token request is pointed at `--runner remove`.
- Runner-add's landing review, round 3: add, install and caps read one caps row (the runner's name, then its
  base without `-N`, then its host), so an added instance stays reinstallable; a reinstall caps an uncapped unit
  while others stay uncapped; a slots file that does not read refuses; the token guard's expansion limit no longer
  denies a loop over the home folder's `actions-runners`, and its arithmetic strip leaves quoted text alone; runner-user and the
  node's berth name the one-time `--admin` step before `--runner install`.
- Runner-add's landing review: the inventory reads actions/runner's `.runner` past its UTF-8 BOM;
  `--parent` takes the space form and a Linux parent; `--admin <alias>` records a sudo login for a host
  whose runner login cannot read other logins (the refusal names it); an add without a caps row for its
  base name or host refuses as `--runner install` does; `--runner remove` and `seed` no longer refuse on an
  unread unit count; a recorded parent keeps the route's inventory login; a `--new` guest alias is checked
  before provisioning; re-provisioning reloads the fence rather than restarting the runners with it. The
  token guard reads an arithmetic `<<` as a shift, survives a heredoc delimiter shlex cannot split, and
  past 512 expansions denies only text that could name a runners path.

- Runner provisioning retains its admin inventory connection and Lima parent in private config for
  subsequent additions, reinstalls and recommendations; R6 checks both guest and parent capacity.
  Inventory scans an account below `UID_MIN` only where its home holds a runner's files, so system
  pseudo-homes are skipped and low-UID runners still count; root and the selected runner login always
  count. Cifence loads through its own `cifence.service`, which touches only its table and follows the
  host firewall's restarts and reloads; provisioning never reloads `/etc/nftables.conf`, whose `flush
  ruleset` would drop other services' tables. The runner user manager starts after cifence. A host
  read as a VM on a Mac with no recorded Mac is refused until `--parent <mac alias>` records it.

- `pr`'s re-judge of an unattended `/finish` no longer refuses a curated diff for touching a gate (the owner,
  2026-12-05: a typed `/finish` makes such a change no safer); it holds what the launch's own slice holds, and the
  finish skill's dnd slice drops "a gated path". The passkey pin (bootstrap.sh's `regatta/board-keys`) is re-judged
  on every unattended road, a sweep's, tidy's or chain's own later edit included.
- one-sandbox S7: `bin/vendoruser.py`, the one account maker for a vendor CLI's macOS user (the group, the user, the
  deny entries, the runner's sudoers rule with its mode set), public; `council-arm-user` and wharf-runs' `builder-user`
  call it. council's agy arm takes its flags from the core's `fence.AGY_USE`.

- Council's Codex and Antigravity scratch homes copy the picked registry row's sign-in file, with the vendor
  fence rechecked against that login, so a quota/ownership pick cannot run on the caller's other native login.
  `run --check` and `redo --check` judge that picked row too: its pick's refusal, its sign-in file and its budget.

- `council redo --run DIR --arms ARM` redoes those arms' designs into the run (`arms-<n>`, the old rows kept and on
  the Receipt), and `council examine --arms ARM` re-runs those examiners on the same draft and papers, the other
  critiques kept, each replaced row on the Receipt; `council redo --check` is the redo's preflight. A stop signal ends every arm the verb started, an arm's own user's group through `kill_as`, and
  drops their boxes. Every arm's prompt forbids credential-shaped strings, fake ones included; the scan names a
  held paper's file and line. `run --check` reads each arm's sign-in (agy's by length alone) and its login's
  budget (council-hardstop). `council examine --draft-from PATH` judges where a copied draft came from as the draft
  is judged; a stopped `council fences` writes no verdict, and a signal its caller ignores (nohup's HUP) stays
  ignored (council-hardstop-fix). Every arm's own path gate (the Claude arm's tenancy, another vendor's fence) judges
  the `--draft-from` origin beside the copy, as main judged the head's draft itself, and the Receipt names the
  allowlist each `examine --arms` re-run read under (council-hardstop-fix2).
  An unattended council's Codex runs are capped per council run and phase kind (its arms, its examine), two each,
  so up to four in one run where main allowed two: the resume road's re-runs need the room (council-hardstop).
- Online TODO lint reads up to 100 pages of the logbook (ask's lookups stop at 30), and a repo whose route is off by
  policy (guarded, a confidential scope without its own logbook, a never-destination, no logbook writer), judged on the
  repo alone, reads no issues, where a route that did not read, or one only the calling session fences, stays unread (S17 build review).
- Online TODO lint reads an issue body edited on github.com, whose lines end in CRLF (S17 landing review).
- `repos --clone` leaves out trust-projects' `answered …` lines (an entry given the external-imports dialog's No) as it
  leaves out `trusted …`, printing only the summary and what failed.
- Runner-add excludes every existing repository runner name and refuses incomplete runner lists.
  R6 uses all logins' installed units and memory caps for adds, installs and recommendations; valid
  inventory-directory links also refuse the read. The token guard retains reassigned values across
  nested shells. Mac provisioning accepts balloon builds by configured SHA-256 and otherwise verifies
  its pinned archive and installed binary before use.

- Runner-add's guest inventory refuses dangling links and files where runner directories belong,
  before provisioning can treat them as empty capacity under R6. Its provisioning templates join
  `autofinish_exclude` with the live installer that loads them.

- Routing cases execute PR and nightly planning with light-only ids and routing disabled: an empty
  `include` preserves the separate id axis and the share lane fallback (ci-solid S2).
- The finish skill's open-items checks hold on keel's `overruled:` and `unread answer:` lines,
  before and after taking answers in.

- Online-lint fixture-source coverage includes helm's backlog and keel's paste-path cases, alongside the TODO
  import suite, so synthetic citations in those peer fixtures cannot become logbook dependencies (S17 review).
- TODO import fixtures construct synthetic issue citations through variables. The online-lint regression scans
  the fixture source itself, so its synthetic keys cannot become real logbook dependencies (S17 review).
- Online TODO lint recognizes an issue's body key after a title edit, while retaining title-key matching for older
  issues and the source-repo and pull-request checks (S17 review).
- Runner-add refuses failed or incomplete inventories and enforces a running Lima guest's aggregate
  runner count against the Mac's physical cores. Linux aliases retain the selected SSH identity;
  generated aliases precede defaults and are checked with `ssh -G`. The token guard inspects
  substitutions in unquoted reader heredocs while preserving quoted bodies as literal data.
- `ci-provider --runner add --new linux` counts the separate `ci` login's existing runners before
  provisioning through an admin SSH login. Failed scans and missing guest unit counts refuse R6,
  including on an already running Lima VM, before provisioning or writing SSH config. New Lima VMs
  allow for guest boot reservations above R6's 2 GB reserve; existing VM allocations stay as they are.
- one-sandbox S6's round 1: council loads against a core older than S6, keeping its own verdict reader and the
  seatbelt; the vendor monthly canary is judged by the wall's own words, whatever the umask.
- council saves its records unwritable by group and others, whatever the umask: under 002 (a Linux node's)
  harness's candidate guard refused the monthly run's own record, so every `--wall vendor` run read unproven.

- one-sandbox S6 review: publish the monthly candidate's run record before starting its arms, so harness
  can bind a wall override to that run. Regression cases use the real fan and candidate judge together.

- `todo-md lint` exempts a bug brief's quoted issue prose in its blueprint copy too (`docs/blueprints/…bl-bug-…`),
  which `pickup seed` writes beside the handoff (issue loop S10's landing review).
- `.github/ci/linux-fast.json` (`ci-solid` S2): empties `rest_labels` (`[]`) and drops the `helm` and `keel` ids (now sharded)
  from `suites`, so light suites and the seven shards run on any share runner (the bare lane) while the five remaining
  heavy ids keep `ARM64`.
- `test_ci_provider`'s signal-window cases hold on a loaded runner (`ci-solid`'s fix round): window-a's 1 s deadline
  applies to the write alone, once its PATCH is in, and "at once" is timed from the stall's start, under 20 s.
- one-sandbox S6 review: wall forwarding belongs in `run_fan`, restoring `council run --dry` and passing both
  explicit fences walls to the arm. Regression cases exercise the actual fan closure and preserve dry-run
  acceptance and refusal rows.

- one-sandbox S6: `council fences --arms codex --wall vendor` keeps a verdict for Codex's own wall, separately
  from each seatbelt road. Only held proof for this host's actual arm user enables vendor starts. The table and
  arm records name the wall; broken vendor proof preserves the seatbelt, torn verdicts refuse every arm.

- `checkpoint.publish_wip`'s push runs with no stdin and `GIT_TERMINAL_PROMPT=0`, so a credential prompt
  fails rather than waiting out the timeout; the side ref's header names the vendor reader, its lease and
  the recovery refs.

- `review-gate plan` reads a ship step's tier from its step's `who:` in the doc at HEAD (shipqueue's `ship_tier`), the
  brief's own `Tier:` line a floor: dispatch runs a step an earlier one raised to principal at that tier, and its review
  is now planned at it, though the committed brief keeps the tier copied at `--ship` (ship-queue's fifth landing review).
- checkpoint's `vendor_denied` (runs-gh-split S2, docs/runs-gh-split-2026-12-01.md): an unattended Codex or
  Antigravity run may read GitHub as one gh command of plain words, each on `hooks/run_gh.py`'s lists (`plain`,
  `read_denied`: 13 read verb paths, or `gh api` with a `repos/<owner>/<name>` endpoint first, and 35 flags); every other
  text keeps main's verdict, any gh command denied, and the refusal names `--jq` and `--limit`. Where a confidential
  scope is fenced, a slug in the text, `GH_REPO`, a remote or a `remote.*.gh-resolved` key, a placeholder other than
  `{owner}/{repo}`, `--search`, a search qualifier's value holding a parenthesis or a blank, and a `gh api` endpoint
  that reads other repositories (an issue's timeline or events, forks, a compare naming a fork) or holds `#` or `;`
  refuse the read,
  "inside the scope" judged by the run's start (vendor_hook's `regatta_start`), never the call's workdir; a git command naming a fenced slug (a remote
  set, a fetch, or a local verb carrying one through `rebase --exec` or `-c`) is refused with its own message; a local
  verb (commit, status, diff…) that names no confidential slug makes no git call, and one whose fence cannot be judged
  passes. The words are judged before
  git or the registry is read, and a registry, a workdir or remotes that will not read, a git past the road's 12 s
  deadline (under vendor_hook's 25 s budget, past which a guard's silence allows), or any crash, deny. The shared
  readers (`strip_heredocs`, `tokenize`, `simple_commands`, `strip_wrappers`) are unchanged; test_checkpoint.sh holds
  probe 11's acceptance list and a differential that runs every text the shape passes through each shell on the host.
- `todo-md lint --online` checks live issue citations against every page of the routed logbook, closed issues included,
  matching the source repo and excluding pull requests. An unread route or page leaves keys unjudged; filing-off repos
  keep the offline road without an issue read (issue loop S17).
- check.yml's `macos (advisory)` job (free CI S4, docs/free-ci-2026-11-03.md): the twin runs the macOS share on
  `macos-latest` too, after `plan`, never read by `gather` and on no pull request (helloworld's nightly holds on any red
  or queued check of the twin PR), its share's outcome and minutes against the 20-minute bar in its last step's notice;
  `test_ci_provider.sh` holds its guards, a status function in its `if` among them (it would run past plan's
  private-repo refusal, billed at macOS rates).
- ci-provider (--runner add): add read-only headroom listing, `--host <alias>`, `--new mac <alias>` (pinned Lima `v2.3.0`, `~/.local/lima` fallback, `templates/runner/{lima-ci.yaml,cifence.nft,guest-provision.sh}`), `--new linux <alias>`, R6 physical-core/RAM-less-2-GB enforcement before slots/tokens, R9 preservation of existing labels, and dynamic `--runner` help naming `wharf/linux-runner-slots`
- checkpoint.py (runner-road-guard): refuse Bash calls asking GitHub for runner registration or removal tokens outside `ci-provider`
- sync.py (evolve-in-place): a tracked in_place record this checkout holds with origin's very bytes is staged
  before the fast-forward, so main moves; any other local change stays and git refuses over it as before. A record
  that cannot be written stages nothing, and an index read that does not answer keeps the record for the next pass.
- `hooks/sync.py`: session start runs keel's `sheep` `hooks_heal` before its sessionpipe notes, so a login dir never
  hooked or an ungated entry is gated, and regatta's Codex entries trusted through Codex, instead of a note an unattended
  run never reads (hooks-everywhere, 2026-11-28). A sheep without it only notes, as before.
- `.github/ci/linux-fast.json`'s `rest_labels` narrows every suite outside its list to those architecture labels
  (x64-light, 2026-12-03: `["X64"]`, so the heavy suites alone use the ARM64 pool); a lane already pinned to an
  architecture keeps its list, and `enabled` false undoes both. The overflow tick reads a share job's labels
  without GitHub's architecture labels, and an idle primary holds a start only when it carries the job's arch;
  a share job of an arch no overflow runner carries holds no quiet stop, and the why line names an idle primary only
  where one carries a queued job.
- `/finish` step 1: a check red with no CI line red, or a failed UNRUN command, goes through wharf-runs' `check
  --main-red` before it counts as failed; a land verdict counts as passed and its `main-red.md` heads the report and PR
  body (the finish-stops study's D2-B). The owner's closing line names a red the compare did not clear.
- `scopes set SCOPE --fence logins|hosts` writes or removes `"fence": "logins"` (refused on an open scope, and wherever
  the edit leaves a `login` beside it), and `--berth HOST [--berth-repos GLOB,…]` adds HOST to the scope's `berths` and to each of
  its repos' own `hosts` lists, each repo said; a repo with no list is named, never given one, and `hosts: []` is
  left; a scope with no `berths` (it inherits every host) is refused. With `--yard` in the same call it refuses: the yard is judged on them in a call of its own. `set`'s line
  shows the fence and the berths (logins-fenced-yard). `--fence hosts`, `--open` or `--confidential` refuses, nothing
  written, where the scope's yard is a shared node its berths name that the flags left would no longer admit.
- check-linux keeps a run going when a newer push carries its patch (landing-churn, 2026-12-02): the concurrency
  group is per head, the trigger of a head whose previous head's run is still going posts `pending`, "waits on run
  N", when `pr carry` keeps the patch, and that run's gather forwards a green to the PR's head (the run still its
  target, so a later push carries from it), while a red or a cancel reruns the waiting head's own run, which then runs
  its own share; a head that does not wait stops this PR's older runs in the new `supersede` job (`actions: write`, no
  checkout, never in a cancelled run), as cancel-in-progress did. A rebase onto a
  moved main, a dropped brief or a step stamp no longer starts the Linux share from zero. docs/landing-churn-2026-12-02.md.
- `hooks/branches.py`'s `evidence()` (for `repos --branches`, `session_note` and `pickup review`) counts only
  the open-item markers a branch itself added (between its fork point and tip) that remain open on
  `origin/main`, instead of counting every open item in `TODO.md` or pre-existing docs it touched
  (TODO.md items by id and read first, past the docs cap; an ask by its own lead, its D-number (past its options, a
  trade-offs table or a quoted label) or else its wording; an item or ask main reworded or trimmed after
  the launch, or whose section main renamed or renumbered, still counts, and an ask main answered never
  does; the pairing stops at the caller's deadline and reads the branch as not checked);
  `bin/repos --fetch` and `--branches --fetch` fetch clones concurrently in a bounded pool (`FETCH_WORKERS = 8`)
  and print how long the fetch took (`fetched N of M clone(s) in X s, K failed, up to 8 at a time`; one at a time it
  took 21 minutes), a failed fetch named by repo after the pool, a confidential scope's repo by no name,
  and `test_repos.sh`'s fence block isolates `REGATTA_CONFIG` from the host's `regatta/projects` key
  (branches-straight).
- The issue loop's S15: `todo-md manifest` sorts `TODO.md`'s items dry (two item sorts and one class a finding through the
  gate's new `todo.kind` and `todo.class`, named paths read against main, a report of ids and verdicts alone), and
  `todo-md move` files the manifest's defect items as `bug` + `imported` logbook issues, cited ids first, then takes
  them out of `TODO.md` and rewrites their live citations to `issue [<id>]`. It stops at the first write the logbook
  refuses, a second run files nothing twice (each issue's marker is looked up in every issue, again under each batch's
  lock), and a mention of a moved id the rewrite does not read is named by file and line. The owner's items, tasks,
  watch notes and split votes stay. An issue writes a citation as `item [<id>]` and breaks each `#N` link, and
  `todo-md lint` fails an item a `todo-moved.json` in the repo says was moved (a merge brought it back), and a record
  that does not read (a merge's conflict markers); a live move refuses such a record, and a manifest in an ignored
  folder. An issue carries the sha of the item's text, so a run that finds it after the item changed adds the new text as a comment, and an item
  edited while the move runs stays listed, named; a mention left by hand exits 3. `move --dry-run` reads the destination
  and the logbook as the real run does; a live move refuses a manifest outside the repo (its record goes beside it, on
  `autofinish_exclude`), and `manifest` refuses a missing `--out` or `--report` folder before any paid call. `--limit`
  counts what can be filed, a `TODO.md [<id>]` quoted in a code span or a fenced block reads `issue [<id>]` in the
  issue, what the live file holds once that id moves (an unpaired backtick opens no span), while any other citation-shaped word in code keeps its words, and a mention outside
  `TODO.md` counts as left by hand only with a `TODO` word just before it (blanks, comment leaders or a string join
  between).
- `checkpoint.publish_wip` accepts an explicit remote lease and a separate, content-addressed
  recovery ref for vendor snapshots. A stale host's publication cannot replace a successor's side ref.

- `checkpoint.publish_wip` accepts a caller-made snapshot commit and an unspaced final offer, so vendor
  builds reuse its forced side ref and push lock without moving a branch. A ready PR's end hold still
  holds its branch while allowing its recovery side ref; spacing is rechecked under the push lock.

- `repos`' clone rule is the core's `repo_clones_on`; `scopes check` judges a confidential yard by it, so an anchor with no
  `hosts` inherits its scope's berths; `github-repo` writes no `hosts` for a new repo every scope that takes it leaves
  open (scope-hosts-readers).
- `hooks/sync.py` runs the overlay's `bootstrap.sh --config` at a session start where its primary checkout moved since
  the config dir's last run (`regatta/.config-at`): under claude-host only, in a detached child bounded by
  `REGATTA_CONFIG_BUDGET` (300 s), logged in `regatta/.config-run.log`, a failure said once at the next attended
  start; never on a primary with tracked edits, nor while `lighthouse/drive` dangles (Drive away: no run, no stamp);
  `REGATTA_CONFIG_ON_MOVE=off|inline` (config-on-move, 2026-12-02).
- /finish step 1: where `check --main-red` stops, `main_red.py compare` asks whether the red is main's on this host;
  exit 75 ends on its ⏳ line naming the shared helm card, and the lander re-puts the landing once health clears it
  (red-main-card).

- one-sandbox S5: `bin/council` locates `wharf-runs/bin/renderrelay.py` as `harness` is found (`renderrelay_bin()`,
  returning `None` when `wharf-runs` is absent so arms still start without a relay) and attaches
  `renderrelay.arm_broker()` in `run_claude()` and `run_agy()` via `vendorbox.Box.seatbelt()` on the arm's own macOS
  user (never on the runner's road).

- Quality's fallback regressions also run the core suite's reporting path, checking that its CI output retains
  the WAIVER and affected filename on success, lint failure and tool failure.

- `/finish` step 10 drafts its report and closing in a scratch file, corrects the Stop gate's
  own findings before sending, and checks the exact final draft again after the launch result.
  Stops and refusals use the same template and preflight. The suite runs that template and its
  command through the real gate for unattended merged, launched, stopped and refused reports,
  while retaining the gate's existing denials. The template carries the shipped PR's link form, and
  step 10 says every PR or issue number is `[repo#N (summary)](…)`: a bare or summary-less reference was
  22 of 26 finish runs' first-Stop refusals in the week to 2026-12-08. The preflight is one line naming
  `paste-paths` by its path, which autofinish-run's allow rules match (finish-stop-pass).

- `quality` limits shellcheck's extended-analysis input to 256 KiB and retries an extended pass killed by
  SIGKILL once with `--extended-analysis=false`, printing a WAIVER with the file, reason and unavailable SC2319
  analysis. Both ends of a changed file's ratchet use the same mode; returned basic lint errors, a killed retry
  and other tool failures still fail. The advisory tree scan uses the same fallback. Chosen over runner labels
  because serialization alone still let a single large file exhaust a small runner: this bounds the expensive
  workload on every runner without changing the owner's pools (it is not a hard RSS cap).

- The issue loop's S4 (`docs/issue-loop-2026-11-21.md` R4, G1): `/todo`, `/finish` (review edges below the bar and step 4's
  open items), `/evacuate` and `templates/code/AGENTS.md` route follow-ups through `todo-md route` — confirmed class A and B
  defects go to `todo-md file` (up to `wharf/bug-file-max` per review loop with `--loop`, class A first, the rest in one
  comment on its first, an outbox receipt counting as recorded, class C and D never filed; `/todo handoff` carries `Issue:`
  when serving a bug), while decisions, physical or owner steps and non-defect work stay in `TODO.md`, so the 10-item cap
  counts lines again. `wharf/bug-file-max` joins `limits` (`plain`, default 3) with `todo-md limit` as its trial read, reading
  the live layer in front of the config.

- `github-repo` registers a new repo inside repos.json's `repos` block, beside its nearest sibling, wherever that
  block sits (it appended to the file's last block, `windows` since 2026-11-18), and adds it to its scope's `repos`
  list. The scope is the one already taking the path by name or glob (a confidential one first), else the one holding the
  repos nearest it by folder (never for an `--owner` repo). An open scope's new repo carries no `hosts` (it inherits,
  as scope-hosts-readers made it), including one placed by its folder; a confidential scope's carries the hosts most of
  its siblings carry (a sibling with none counts for the berths), else its berths as the core reads them
  (names only, `[]` narrowing to no host). A re-run over a line already
  written hands knowledge-commit the judgement (`--in`), never a `--review` it may refuse. A path naming no scope keeps `wharf/hosts`, with one line naming the hand step. A change that grows a scope's list waits for knowledge-commit's review, whose refusal is printed whole; the
  edit keeps every other byte, checked by a re-parse that refuses a key written twice.
- `ci-provider REPO --overflow reading`: what an overflow tick reads from GitHub (the Linux share's labels, the
  runners, the queued jobs) as one JSON line, read-only (no ssh, no switch, no state, no lock), for lighthouse's
  `burst` (ci-burst-vms S1). Exit 3 on a read that failed.
- `/finish` (rabbit-holes S8's fix round): a build's unwritten split follows exit 5's owner Redesign? road. The
  landing never takes over the split or keeps an empty review loop open after `end land-split`.
- ci-cache: a Linux runner's job downloads what it must and no more, the image still its only cache (no mount, proxy
  or host credential: the isolation cases stand). check-linux.yml's seed step (ci-checkout's, on main) fetches
  main's tip and the pull request's head alone: 0.2 MB and 3 s over a seed of the day, where `actions/checkout`'s
  `fetch-depth: 0` fetched 21.5 MB in about three minutes (measured 2026-12-02); it now reads the container's
  interface counters first, for the download report. The image
  bakes an npm cache of every `package-lock.json` on origin/main (`NPM_CONFIG_CACHE`), so a suite's `npm ci`
  downloads nothing (helm's: 27.7 MB a job before). The seed and the lockfiles lie once a host and repo, in the
  runner login's `actions-runners/.dist/seed/<owner>/<repo>`; `ci-provider --runner seed` sends them again (no
  bundle where the host holds origin/main's tip) and builds the image with the build's cache from the tarball the
  install pinned, registering nothing and cutting no job, refused to an unattended caller and for a name another
  registration holds; the weekly rebuild reads the same folder, and the two take one lock. So that no cache
  hides a missing bake: `.github/ci/fetch-meter.sh` prints each job's downloads by phase (the container's interface
  counters) and by package manager (wrappers on the suite's PATH, a cache hit as zero), with a warning for each
  download the image should hold, in check-linux.yml's suites and the nightly's; and `--runner check` gains the
  bake's cases, which fail where the image is behind the repo's pins (Node 22, the claude CLI, ruff, shellcheck),
  its seed more than 14 days behind origin/main, or a lockfile does not install by `npm ci --offline`. A host
  takes all of it at its next `--runner install` (docs/ci-cache-2026-12-02.md, S2).
- `pr merge --board` refuses a PR no `pr ready` curated (a `WIP:` title or a tool's hold note), says `pr: merge
  unclear` where GitHub did not answer the merge in time (never `NOT merged`), refuses `--board` off GitHub, and
  reads the core's `KEEL_NO_NOTE` only where the core has it (an older core: `pr ready` goes on, a board land refuses).
- `pr merge --board` words a required check that is not green by its state: still running asks for a press once it
  passes; failed asks for a rerun or a new head; a job GitHub never started sends the land to `/finish`, whose merge
  takes the local pass. `pr` carries a new-giant waiver past 3,000 lines (TODO.md [pr-split]).
- `pr ready` marks a keel-held launch's PR body with the keel's no (the core's `KEEL_NO_NOTE`) and carries it
  through every later `pr ready`; `pr merge --board` refuses a PR that carries it.
- A scope's knowledge home, its in_place git-ignored, is reviewed as the plain PR repo `pr route` says it is (evolve-in-place-followups; a changed rule, the finish skill's step 1 says so): review-gate's lane judges the in_place entries by `pr`'s new `entries_route` (the judge `pr route` prints, now taking a ref and a checkout), so a docs-only landing there takes the docs lane; only the vault keeps the full review. checkpoint's prompt note on such a main says nothing commits its ignored records, never `knowledge-commit` (which exits 2 there),
  judging the records it names (an untracked overlay's included) with `entries_route` in-process. sync.py's fast-forward of a main with in_place refuses, naming each, where origin adds a path under in_place that this checkout holds with other bytes (`ff_in_place_blockers`; an ignored file outside in_place, sync's own excluded overlay among them, or a byte-identical copy moves as before), and names the file git's own untracked-files refusal lists (read under `LC_ALL=C`), so an ignored same-day draft is never replaced in silence by the landed copy. github-repo's main_reader gains the core's `tree`.
- Heavy Linux suites temporarily take extra runner labels from `.github/ci/linux-fast.json` on self-hosted PR
  and nightly matrices; its `enabled` switch restores the normal share in one edit. Hosted defaults, scope and
  timeout caps are preserved. Offline routing tests exercise both workflow planners and runner eligibility.
  A PR head forked before the helper runs on the lane alone. `ci-provider`'s `by_variable` reads
  `fromJSON(matrix.runs_on || vars.…)` as the variable's route, and `literal_runs_on` still lists that runs-on
  unread (its rows may name any label), so `--runner caps` and `install` judge those jobs by the variable's
  labels as before and keep the guard on a label the file's text names; the helper refuses any extra label but
  GitHub's architecture ones, which caps never holds.
- `hooks/run_gh.py`, new: a dispatched Claude run's deny rules for `gh` (`claude-rules`), which wharf-runs' dispatch
  takes in place of its one `Bash(gh:*)`. The twelve read verbs (PRs, CI runs, issues, search, `gh api` with no method
  or body) are no longer denied and go to the classifier; 65 verb paths and 17 patterns, in 376 rules, deny the rest,
  the run's own PR create, edit and comment included (TODO.md [run-pr-body]). Its `gh_fence` reads the registry for
  the run's repo: a confidential scope's slugs, `gh search`, `gh status`, `gh api` outside `repos/`, `GH_REPO`, the
  roads that name no slug (`{branch}`, `gh-resolved`, `--search`), git's url rewrite, a percent-encoded git remote and
  a `gh api` endpoint led by `.` or `//` are denied to a run outside
  that scope, and a registry or core that will not read denies every gh call (runs-gh-split S1, 2026-12-01; D1-A of
  docs/runs-gh-fence-2026-11-25.md). checkpoint is unchanged: an unattended Codex or Antigravity run is still denied
  every gh call until the split's step 2.
- `ci-provider --runner install`'s Linux image bakes each check-linux job's tools (Node 22, the claude CLI at
  check.yml's pin, ruff and shellcheck at tools.json's) and a seed of main's history, and check-linux's suite job
  checks out the PR head and main alone over that seed, actions/checkout only where it cannot: no download in the
  tools step, a fetch of a few MB in place of every branch and tag (ci-download, 2026-11-30; ci-checkout, 2026-12-01).
- `quality` runs one shellcheck at a time: each holds 2-2.5 GB on a large suite, and a change to three of them ran
  six at once until a CI runner killed one (-9, rabbit-holes S8's pull request).

- The seed reaper asks no queue under `CLAUDE_HOOK_NO_GITHUB` (reap_guard keeps every pushed branch then).
- The session start's seed reaper spares an empty branch dispatch's queue holds (`queue_holds`; a queue that gives
  no answer holds them all): a seed `dispatch --ship` queued behind its predecessors was archived after 14 days.
  `pr restack`'s red road no longer raises on a stop when no path changed on both sides.
- `pr restack` settles a stop in keel docs with `keel merge-driver --resolve`: two steps of one ship built side by
  side stamp adjacent step lines, which git's plain merge reads as one conflict. keel takes each step line from the side
  that changed it and derives the Status line; the carry judges that doc by its own lines, the derived Status line
  aside, and CI's `pr carry` runs the whole line on that push (ship-queue's fourth landing review).
- one-sandbox S4: `council`'s Claude and agy arms compose through the core's vendorbox `Box` on the seatbelt, in place
  of its own `Fenced`; `claude mcp list`, `codex features list` and `codex login status` start through
  `vendorbox.listing()`. The same calls with the same arguments, in the same order, and the same refusals.
- `/finish`'s G4 runs helm's `ask apply` for pending board feedback `keel landing` names in this worktree,
  then judges again; a kept row, or intake in another worktree, holds the branch.
- hosted-ci-never-blocks: `pr merge` lands a GitHub PR whose failed required contexts are all jobs GitHub never
  started (a completed failure with no steps, no runner and GitHub's not-started annotation, the core's
  `NOT_STARTED_RE`, all three: a billing stop on 2026-11-28 failed every hosted job so; the shape without the words, which
  a PR's own broken `runs-on` may make, or annotations that do not read keep GitHub's verdict, D1-A of the fix round) on `check --verify`'s VERIFIED pass of the head's
  tree, said once a head in a PR comment holding the verify record and posted as a `success` status of each such
  context, its target that comment. A context still running or not reported, one that ran and failed, a cancel or a
  timeout in a status's run, a status's run still going (a rerun), a rerun GitHub never started after an earlier attempt that ran and failed, a check state that changed while the pass was read (a
  rerun), a NOT VERIFIED pass, or a record GitHub would not take keeps the merge refused. Where the protection binds a
  check to the Actions app, the status does not count and the refusal says so; a moved head keeps its own refusal.
  check-linux.yml's `gather` exits 0 once GitHub took its status: the status is the verdict, and a failed poster
  beside suites GitHub never started read as a job that ran. A context GitHub never started beside one still running
  (in either order) gets its local pass posted at once when it is status-only (check-linux's), and the merge then waits
  on the rest alone, so automerge lands it when they pass; a never-started check run (`check`), whose posted status may
  not count, keeps the `pr merge`-again road once the pending checks end (without the `is still running` automerge
  wording, in either order), and lands at once if every peer passes or transitions to never-started during the wait
  (sharing one `AUTOMERGE_WAIT` budget, re-checking peers before writing so a real peer failure never posts a local
  pass, and recovering if a pending peer transitions to never-started while polling). Unarmed squash-only repos refuse
  with `merge_method` before local verification, PR comment/status writes, or rerun advice; `check-linux.yml`'s carry
  narrows prior-run greens to Actions or CircleCI `target_url`s so a PR's local-pass status never carries as Linux CI.
  The wait for a pending peer beside a never-started check run is the same in either order of the required
  contexts; a peer that had passed must still pass after the verify; a posted status-only context stays in the
  merge's wait, so a rerun's `pending` there merges nothing; and a token the protection endpoint answers 404 (a
  machine account) reads the required list from the branch's own read for this road. A context whose kind
  (check run or status) will not read stays in that wait, and a head's local-pass comment is reused only when it names
  every context posted now, so a peer found never-started during the wait gets a record of its own. The pass is
  verified against the head's fork point from the base, as GitHub rebases at the merge (`strict` off): a landing on
  main during the local line no longer refuses it (the A3 road keeps its rule that the head holds main).
  Every run of a context on the head is judged, back to its newest green (check runs with `filter=all`, every status of
  the context), and every history listing is read to its last page: a later run GitHub never started (a reopen, a draft
  toggle) hides no earlier run that ran and failed, and a run rerun whole three times hides no attempt past row 100
  (the landing review's two S1s, 2026-12-01).
  A posted check run, which the merge's wait cannot watch, is judged again just before the PUT (the core's
  `before_put`): a rerun of it that ran, or one still going, refuses. An earlier run of a context cancelled before a
  runner took it is no verdict in the history walk, as `check --ci` reads it (the landing review's round 2).
  `tests/test_pr_local_pass.sh`, 23 cases; `tests/test_ci_provider.sh` carry and `gather` cases.
- overhead-roi S8: a finish's review-gate line stamps `audit` True where `build-review covers` says the loop is in the
  audit share (`wharf-runs/landing-audit`), None where it cannot tell; a build round's stays False. The floors suite
  reads the audit share at its loosest (0) and adds F3's yard case: a Claude loop clean on a gated path is covered for
  /finish and never for the yard.
- `pr merge` lands a PR in a repo that allows merge commits only (the core's `merge_method`), and refuses one
  allowing neither rebase nor merge commits, never squashing. Its rollback line reads the merge's shape back from
  origin: `git revert -m 1 <merge>` for the merge whose other parent is the PR's head, the range after a rebase merge as
  before, and `rollback: none` with why (worded by the landing's shape) when another landing's merge is in the window and none
  is this PR's.
- `pr merge --board FILE` (helm-board-ux S5): the re-judge of a board land `autofinish-run --by board` started. It
  verifies the owner's passkey again (wharf-runs' `boardsign.py`: the pinned key, the PR's head as GitHub has it now, an id
  the start judged for that head minutes ago, never refused, never landed: a signed file is no standing yes), refuses
  a required check that is not green rather than waiting, merges the signed head as the merge's `sha`, a held PR's
  `hold` label kept, so a head moved since is GitHub's 409 (an unheld PR is never labelled), and runs the carried pass after (a
  failure there never reads as a refusal). An unattended caller is refused.
- review-gate's merge call (`review-gate.merge`) starts `claude -p` in `gate.claude_env()`, so on a token login it carries the
  login's token (token-children); the council's Claude arm gets a token home's token from the core's fence.
- overhead-roi S5: review-gate's two size thresholds are the live key `wharf/review-tiers` (`one=100,xhigh=1000`, a
  project-shaped limit, bounds in the code: one 0-300, xhigh 300-5000); a gated path's top effort and a principal build's
  tier stay code no value reaches, and a gated path off classes 1 and 2 keeps the small lane and its one round only
  under 100 lines whatever `one` says. The lane names D2-B's `floor` path (a judge or a leak gate itself,
  never what it loads), which keeps the one round only under 100 lines whatever `one` says. Paths are matched with case
  folded, as bin/autofinish folds them, and a package that shadows a judge's module is a judge's path too (TODO's
  overhead-s6-left, closed). `tests/test_floors.py`: every overhead dial at its loosest on a scratch config, each of the
  ten floors still refusing.

- checkpoint judges a path under the NAS root (`lighthouse/nas`, the core's `hooks/nolookup.py`) by its text and
  never looks it up: `cd` targets and `-C` folders (the branch log's walk included), a file tool's path, the record
  and force folders' checks, an unattended run's words and suites (the home repo's NAS-hang record, D1 A). Such a
  path is outside every checkout: a git step whose folder lies there is allowed and claims nothing. A path that only
  passes through the root on the way has each passage through it cut out first (the core's `nolookup.fold`, the
  parts outside kept as typed) and is judged where it lands. It has no time budget
  of its own, unlike lighthouse's secrets_guard (TODO.md [checkpoint-budget]). Cases: tests/test_checkpoint.sh, "the
  NAS root".
- checkpoint's, branches', sync's and worktree_allow's broad-and-silent handlers carry their boundary reason as a
  `cq: broad-silent` marker (code-quality S11).
- `templates/code/git-hooks/pre-commit-knowledge` (idea-redaction S3, ported from the overlay, 2026-11-28): the notes
  repo's pre-commit, linked by the overlay's `bootstrap.sh --hooks`, refuses under `ideas/` a redaction sidecar and a note
  that drops its `redactions:` line, and, once some note carries one (redaction is live), an idea note's added line
  shaped like a phone, an e-mail or a key token (sparks' regex layer, a drift case keeps them equal) and a new note
  without the line. A note is a dated name sparks files (`ideas/<yyyy-mm-dd>-….md`), so README.md, the triage files,
  research/ and proposals/, which quote dates and numbers, are never judged; a crash-left `*.redactions.json.tmp` is
  refused as a sidecar; its git grep runs `--no-color`, so `color.ui=always` cannot turn the live rules off. Tests in `test_pre_commit_knowledge.sh`.
- checkpoint: a hand-over tagged `handover_by: dispatch` (dispatch's hand_lock, typed-send Do 4) survives the
  sending session's typed prompts for OWNER_TTL (2 h) from the hand-over, and its writes, so the run it handed the
  worktree to is not locked out; past that a typed prompt withdraws it, as an untagged mark; the run's
  first write takes it, unmarked, and holds the sender out.
- `scopes set SCOPE --ops-mode dnd|yolo` (the issue loop's S6, R7; lighthouse-ops-sense D4-B): how far a fix branch
  of the scope lands by itself, read by wharf-runs' autofinish (absent reads `dnd`). The key's one writer, the
  owner's alone: refused, a lowering and a dry run included, to every unattended marker the core's
  `unattended_caller` reads and to the desk's job (`LIGHTHOUSE_DESK`), and helm's `raise_refusal` is asked besides
  (a helm that will not load refuses). `scopes check` names an `ops_mode` that is neither dnd nor yolo.
- The pre-push template's A2 door, three latent edges (class B, from a project's build review of its copy): which
  refused lines are main is read by a shell loop, not `grep`, so a missing or failing grep no longer reads as
  "only main" and lets a judge that admits main pass a tag or a deletion beside it; the config dir's `home`
  line is trimmed as `main_push.py`'s `door_ready` reads it (cut at a CR, blanks stripped), so a CRLF home no
  longer reads ready there and missing in the hook after `pr merge` moved main; and `door` starts empty, so an
  inherited one never prints the no-GitHub words on a GitHub repo. test_forge covers each with a stub judge.
  The installed copies refresh with `repos --hooks` on each Mac once this is on main (node-up runs it on a node).
- code-quality S14 (D5-B): `.github/workflows/types.yml` runs pyright `basic` for Python 3.9 (the npm tarball
  `1.1.414`, pinned by its `sha512` integrity sum) on `schedule` and `workflow_dispatch` only, over every Python
  file under `modules/` that `qualitylib.kind()` names (`.py` and extensionless python `#!` tools). Green whatever
  the error count; red when pyright does not complete or `summary.filesAnalyzed` falls short of the list. Its JSON
  is kept as a 35-day artifact, and one line (errors, by rule, by module, skipped) goes to the job summary.
  `PYRIGHT_SKIP` leaves out a file pyright never finishes on: `modules/helm/bin/stalls_tick.py` ran past 540 s
  alone, while the other 377 files took 269 s on one thread (2026-12-11); a run past `PYRIGHT_TIMEOUT` ends
  in one line, not a traceback. On `.helloworld/allowlist.txt`; test_quality covers the workflow's shape and
  both scripts on stubs, and fails when the workflow is missing.
- `/finish` takes a review round's exit 6, a land and split (rabbit-holes S8): it writes the split, ends the landing's
  loop `land-split` and lands; where a split ended the branch's step, its verifier reads a raised item a carried finding
  names, below S1, as `verdict: CARRIED`, and step 4 counts the carried findings as recorded in the split's step.
- `/todo` dispatches its next build using the brief's agent tier, without translating it into model flags
  (model-pin-why, 2026-11-25). Exceptional dispatch model and login pins carry their own reason flags.
- `council`, `review-gate`, `pr`, `branches.py` and sync.py load their peers through the core's `common.load_source`; sync.py's detached usage-report child takes the loader's own steps, and council and review-gate fall back to them on a core without load_source (`_core_load`). Python 3.15 removed load_module (code-quality S4).
- sync.py names an owed claude-host sitting at every session start on a Mac, to the owner and the model, until it
  is done (wharf-runs' `rc-hosts --owed`; about 0.2 s, and no wharf-runs or a refusing rc-hosts is no note); never
  in an unattended run, which can neither sit it nor tell the owner.
- The pre-push templates (the code repos' and the knowledge repos') let an agent create `refs/lookout/claude/**`, keel
  lookout's take of an event (lookout-realtime S7): creation only, so an existing take is never moved, and never a deletion. A clone's hook refreshed by `repos
  --hooks` before any host arms `keel/lookout-take`; one that predates the row makes the take fail closed.
- `new-project` starts every repo at `autofinish: all`, one without a check included: its template
  `check.yml` fails on purpose and `pr merge` waits for main's required `check`, so nothing lands until
  the check exists.
- /finish: step 11.4 merges on every host unless the landing ladder held the launch; the other Mac's "Merge now?"
  question is gone (never-block S2, the owner's D2-B of 2026-10-25; other-mac.md keeps automerge, `merge: auto` and a
  landing another host put). An owner's stop on an unanswered item records its wait (`autofinish-run lander wait`)
  and names one move, no lander line (stops.md); main's red stays check.md's `main-red` card; every other owner stop
  keeps the line. `pr merge`'s docstring says the same.
- `repos --github` and `github-repo`: every repo's `main` gets baseline protection where it has none (a pull
  request required, no review, no check, no force-push, no deletion, admins not enforced; `common.baseline_protection`,
  after the CI settings, so a required `check` they set survives). Protection that exists is never overwritten; a
  knowledge repo and one that writes `main` in place (`in_place` in its workflow.json) are reported only, and one
  whose workflow.json cannot be read is reported, never applied; a 403 is said in the line; a PUT is read back
  (baseline-protection). `in_place` is read as checkpoint reads it, the registry's `workflow` overlay included where sync.py
  applies it (`checkpoint: true`, no workflow.json or `.claude/no-workflow` tracked on main, each read once, a failed read
  never False; the line names repos.json as the source), and an entry main's root `.gitignore` ignores (every
  probe path under it, so a pattern for one file name never counts) does not count, as `pr route` judges it, so a scope's
  knowledge home is protected; a
  404 is checked against the branch's own `protected` field, so a token without admin rights reads a protected main
  as protected, and so does a main a repository ruleset alone protects (`protected: true`, `protection.enabled: false`,
  probed on public repos 2026-11-25), which gets no classic protection on top. An exempt repo's line comes from the
  same branch read, never "unprotected" from a bare 404; `github-repo` gives an `in_place unknown` line no
  `repos --github --apply` hint, which that command would refuse again, and reads main's files as bytes, so one that is not UTF-8
  reads as unknown, never a traceback mid-creation. With `main` requiring a pull request, only an admin (the owner) pushes it directly.
- github-optional S4: `pr` reads an older core with no `forge()` as GitHub, as its siblings do; `lib/main_push.py`
  exits 5, not 3, when it fails before reading the forge, so pre-push prints its GitHub words, never the door's.
- `repos --clone` and status inherit scope berths when a repo omits `hosts`; `hosts: []` stays
  GitHub-only; an explicit `hosts` list clones as written. An inherited list uses the same scope policy as dispatch placement. `--github --apply`
  invites the machine account by the same rule, and a spec with no `github` is skipped, not a crash.
- `pr route` says how /finish launches a repo: `route: vault` only when the base's workflow.json lists
  an `in_place` path git tracks and the base's `.gitignore` does not ignore, else `route: pr`; the finish skill's knowledge-commit road keys on it,
  so a scope's knowledge home with memory/ and dreams/ git-ignored lands as a plain PR repo (2026-10-31).
- `/todo handoff` says that `pickup seed` bases on this session's branch where the brief's Course doc is only
  there (wharf-runs' seed-plan-base, 2026-11-24).
- `todo-md route|file|drain` (the issue loop's S2, docs/issue-loop-2026-11-21.md R1–R5): where a repo's registry row, or the
  scopes that hold it, says `issues: logbook` or a private `owner/name`, a confirmed class A or B defect becomes one quiet
  logbook issue, titled `<repo>: <finding> [<key>]`, labelled `bug`, its head a field a line; a review loop files three at
  most (`wharf/bug-file-max`), class A first, the rest one line each in one comment on its first (a finding it lists stays listed while the loop has a filed issue). Absent, `off` or
  anything that does not read keeps the TODO.md road byte for byte (`route` prints `todo <why>`, exit 1, which no other
  outcome uses: 3 a part held, 4 an unexpected error); a guarded repo or session files nothing, and a repo or session
  (its folder, its transcript's start folder, its project) in a confidential scope only into the logbook that scope
  names as its own; a Codex or Antigravity session, whose start folder it cannot read, files nothing. `route --check` reads the destination once (private, Issues on, not archived, push for labels); a
  filing that did not go through waits in the state folder's regatta/bug-outbox, its marker written before the request,
  one filer holding the outbox at a time (a call that waited past the lock waits whole, filed later by the same steps,
  so its loop's cap and one comment hold, and a finding whose key it then refuses held there for a person, as is one a drain finds the key of in use, until the defect is filed or listed under any key, which drops it, a drain's hold taking it out of its loop's record so the loop's next round judges it again and its next filed issue carries the loop's comment); a key is looked up by search beside the recent list; `drain` routes each
  entry again and sends only what the calling session's fence allows (`drain --all`, the ask poll's, names no
  destination). A beacon config that is there and does not read turns filing off: the contacts inbox is never a bug's home. `todo-md lint` takes `issue [<key>]` as a citation, judged for its form (lower case, never a link).
- Quiet without GitHub (github-optional S3, 2026-10-24): the checkpoint opens no WIP pull request on
  forge `git` (the branch still goes up), and on `none` pushes nothing and says nothing, as with no
  origin; sync.py fetches nothing on `none`. `ci-provider --protect` and `--runner` refuse in one line
  where the forge is not GitHub; `--to`, `--compose` and status still work on the checkout's files.
  The mid-turn side-ref push (`publish_wip`) is as quiet on `none` as `publish()`; `pr hold`, `restack` and
  `stuck` refuse in one line on a forge that is not GitHub, in the words helm's lander tick reads as a skip
  (re-ported onto main, 2026-11-24). The landing review narrowed A2: the remote's main as it stands must hold the
  opt-in too (a branch's own commit merged into local main opens nothing); `pr merge` on `git` asks that door
  before main moves, so a detected or registry `git` merges nothing; checkpoint's text guard denies an unattended
  run's main push (its road is `pr merge`) and a repo whose pre-push lacks the door. Round 2: `pr merge` also asks
  that the repo's pre-push carries the door and can find its judge (`main_push.door_ready`, shared with checkpoint)
  before main moves, and a push that does not end in 120 s prints the rollback line; the judge tests the fast-forward
  before the opt-in, and exits 4 silently where its door does not apply, so a GitHub repo's refusal reads as before;
  an origin with a GitHub slug always takes pr's GitHub path (the overlay's suites fake GitHub by the slug alone).
- The architects' step rule names `dispatch --ship <doc>` and a step's carry note; `/todo`'s handoff points a whole
  plan's build at it (ship-queue, 2026-11-24).
- `checkpoint.py` appends `(session, repo, branch, ts)` once per `(session, branch)` in a worktree to
  `<usage_data>/<host>/branch-sessions.jsonl` via a detached `usage-report` child (so a hung mount never stalls a
  hook), recording adopted subagent `claude/*` worktrees and `git -C` / cross-checkout writes whose session
  transcripts stay in another folder (`trim-builder-join`). Each row carries `kind`, `write` or `push`; a child whose
  own key another child is writing exits, so a blocked data file holds one waiting child per key, and one with another
  key waits up to 15 s for the marker's lock, so a second key in one Bash call is never dropped; a failed
  recording never changes a verdict, and the recorder never adopts or claims a spawned `worktree-*` itself.
  A repo off the workflow gets no row and no `.git/claude/` from a git step, and `cd -P dir` / `cd -- dir` are read as
  `cd_dirs` reads them (the first word that is no option), so a row never names the folder left (the landing review,
  2026-11-26).
  A cd judge_bash's shape does not read (`cd X; git commit`, a trailing `&& echo`) no longer records the folder left
  either: the step is recorded where the cd went (the second landing review, 2026-11-26).
- `fork_claude_session.py`'s `open_in_terminal` takes a token login's `CLAUDE_CODE_OAUTH_TOKEN` as its file's path
  (pickup's `shell_env`, from account's `token_file`) and reads the file by shell substitution as the Terminal starts,
  never embedding the token in the script.
- Landing without GitHub (github-optional S2, 2026-10-24; the owner's A2 and A3). On a repo whose forge
  (the core's `forge()`) is `none` or `git`, `pr` opens no pull request: `status` and `ready` say so, and
  `pr merge` fast-forwards main in the primary checkout once wharf-runs' `check --verify` finds the whole
  check line passed for the tip's tree, then on `git` pushes main. The pre-push template admits that push
  per repo, through the new `lib/main_push.py`: only with `"forge": "git"` in main's committed
  workflow.json, a URL that is not GitHub, local main itself, a fast-forward and the whole line passed;
  checkpoint's command-text guard admits `git push <remote> main` on the same forge test. GitHub repos
  decide exactly as before; `tests/test_forge.sh` replays every pre-push case main had. `/finish` step 11
  takes this path when `pr status` names a forge that is not GitHub.
- `scopes set SCOPE --sheep-publish status --sheep-team SLUG` names a confidential scope's session default: its
  Claude Code sessions send status to spacesheep, never a transcript; `pages` and a scope with no block do the same
  (sheep-status-only, 2026-11-24).
- sync.py moves a pre-2026-11-16 `claude/carried/` stash folder (carried.py's old stash name, the carries record's
  file) whole to `claude/carried-stash/legacy-<stamp>/` once per repo, saying so in the session-start note (or `pickup seed --beside`, where it moves first), so
  `keep_carries` can write the record again and merged worktrees are reaped there; `branches.free_carried` is the one
  mover, and `keep_carries` calls it too.
- queue-no-eat S9 (R11): `/finish`'s pushes (step 11.2, a sibling repo's, the rewrite after an objection) name their head, `--force-with-lease=refs/heads/<branch>:<tip>` with the sha written out, never a bare lease or a `+` refspec, so a host back after losing its claim cannot overwrite a newer push. `pr merge` passes the head its check judged as the merge's `sha`; GitHub's 409 at a moved head stops the landing on its own line (`NOT merged — the PR's head moved after the check`), never retried nor waited on as an automerge. The template's automerge.yml arms with `--match-head-commit`, and this repo's with `expectedHeadOid`, so a push since that run arms nothing; its own run arms the newer head.
- checkpoint's hand-over block says what keel's `line_wake_text` says wakes the session (lookout-realtime S4): the
  lookout's watch where it reads every doc's page, the pass where only it does, else `sheep wait`; an older keel
  without it keeps the pass-or-wait reading. The finish skill names the watch beside the pass.
- `bin/runner-daemon`: a repo's further Mac runners for a login with no desktop session, as LaunchDaemons, with PyYAML
  for the login's python3 (the owner's "2-3 mac runners" on a laptop, 2026-11-21); its suite `test_runner_daemon`.
- sync.py starts lighthouse's `drive-limits ensure` detached at each session start and says its note (no repo named) once
  at a later one; `scopes set --confidential` runs `drive-limits apply --scope` on the registry it wrote.
  `REGATTA_DRIVE_LIMITS=off` turns both off (test_scopes does, suite-wide).
- `bin/ci-provider --runner token`: a registration token on stdout alone for runner-daemon's `--token-file`, after
  install's fork refusal and its write-collaborator warning.
- `pr ready` and `pr merge` re-judge the yard's run record (`by: yard`, autofinish-run's landing with no session;
  framework-overhead S8) as a hand-over's: handed_held, and the mode read again.
- review-gate's `principal_brief` reads a brief /finish step 5 removed from step 8's `<branch>-raw` backup when the
  curated history no longer touches it, so a principal build that ran no preparation keeps its top tier on the local
  road, which reviews after curation since overhead-s7 (its landing review). The newest dated brief wins among every
  removal there and the preparation receipt's intent, which counts beside them only while its prepared tip is on
  HEAD's history or, after /finish's rebase rewrote that tip, while its raw is still the `<branch>-raw` backup.
- review-gate's `principal_brief` skips a removed brief whose removal left its `.review`: a preparation keeps a spawn's
  seed commit since overhead-s7's D7-A, and the seed's older text stood in for the prepared intent's tier. /finish's
  step 5 removes a prepared spawn's `.review` with no brief beside it, judged by the commit that removed the brief.
  `pr strays --accept-prepared` refuses a prepared history holding a spawn's seed commit (a commit adding a
  `docs/handoff/*.review`): retained, it reached main and the core judged a later seed of the same path by it, so a
  prepared spawn takes /finish's ordinary curation.
- `pr ready` and `pr merge` re-judge a `--by tidy` landing (tidy-pass S2) as they do the sweep's: a curated diff
  that touches a gate holds it, never an unwatched merge.
- The architects' shared body teaches a step written in parts: a bold title, one sentence and every field on its first line,
  `status:` last, then its parts as sub-bullets of at most 30 words, which the Course page draws as a card (keel-requirements S2).
- override-intent S1: council's spawn gate files the core's `override_notice` when it passes an owner override.
- checkpoint denies every session a hand write of the overrule mark's folder (`run-seed/overrule`), as it does the
  force mark's, naming that mark (scope-judge-override).
- `pr restack` judges a local branch that is no ancestor of the PR's head by content (tidy pass S5): where each
  path the branch changed against its merge base with main has the head's tree entry, or merges three-way into the
  head's file (`git merge-file`) leaving it as it is, and no path the head changes was reverted by its commits
  (merges' own edits read), the branch main rewrote under it is no refusal; a brief it created under `docs/handoff/`
  that the head lacks is no work. A diff text with its hunk headers dropped read an edit in a second identical window
  as the head's (the landing review), so the content decides. A refusal names the paths the head lacks, and a worktree
  on such a branch is named on its pre-curation tip with no reset advice (docs/tidy-pass-2026-11-05.md S5).
- `pr stuck`'s owner of a repo in no yard is the primary laptop (the first of `regatta/laptops`), so two laptops never
  both read it, and a `regatta/laptops` that does not read names no owner; `repos` checks no machine-account invitation
  for any laptop; `/finish`'s step 11.4 takes the laptop's path for a landing any laptop queued (docs/two-laptops-2026-11-19.md).
- `review-gate`'s merge line carries the stamps trim reads (overhead-roi S1, R3): `dials` (`wharf/review-tiers`, the
  two size constants a later step makes live), `band` (`docs`, `lt100`, `lt300`, `lt1000`, `ge1000`, by inserted lines
  and the lane's prose rule; None where the size does not read), `judge_path` and `judge` (the lane's judge path, read
  at every size through `lane(..., full=True)`; None where the paths do not read) and `audit` (False until the audit
  sample, S8). New `band()`, `dials()` and `stamp()`; additive keys, and a line before them reads as unstamped.
- `pr`'s stray gate judges and names its reference from one read of the accepted record (`strays_ref`): a second read
  printed another session's notice twice, and a record changed between the two exited "baseline is invalid" in place
  of the strays found (overhead-s7's D5-A round's build review); the `strays` verb prints from that read too.
  `review-gate`'s principal read takes a build-review without `prepared_intent` (an older wharf-runs) as nothing
  prepared, where every branch with no brief read as a principal build.
- `pr`'s stray gate reads another session's accepted prepared tip for its validated new prose (the raw backup stays the
  reference), so a later session's `pr ready` or `pr merge` no longer reads the docs `/finish` accepted after preparation
  as strays; one that does not validate still reads as absent (overhead-s7's D3-A round).
- `scopes`: a top-level `windows` object in `repos.json` registers a repo's own VS Code window that is not a
  scope (`{"<repo>/<name>.code-workspace": {"folders": [...], "settings": {...}}}`, the first folder the repo the
  file sits in). `scopes write` deploys it exactly as a scope file (in place, content compare, kept worktree
  folders, `.git/info/exclude`, lock, `--dry-run`, `--from`), leaving out a folder not cloned on the Mac with a
  note; `scopes check` refuses a bad anchor, file or folder, and a window holding a confidential scope's repo.

- Document the implemented `sheep.publish: all` session grant alongside the Team page policy,
  including privacy fences that still apply.

- `worktree_allow.py` and `install.sh --hooks`: wired on `PermissionRequest` with no matcher (so every tool's permission
  request reaches it, not only `EnterWorktree|ExitWorktree`), and in an unattended run (`CLAUDE_UNATTENDED` /
  `REGATTA_UNATTENDED`) any permission prompt that is not an approvable worktree entry or exit — in the session or any
  `Agent`-spawned subagent, including a `Bash` call touching a `.claude*` config dir (`tool-results/`) — is denied at
  once with `"refused: unattended run, no one to approve; take another road"`; attended sessions keep their asks
  (`unattended-ask-deny`).

- sync's archive pass prunes a prepared build's local source pins (`refs/build-intent/<sha>`, `pr`'s
  `refs/claude-accepted/<tip>`): each is dated in the git dir's `claude/pins`, and `branches.prune_pins` drops it a week
  (`ARCHIVE_TTL_DAYS`) after its date once no receipt and no live or archived branch names it; an unrecorded pin is
  dated the day it is first seen (overhead-s7 D1-B, the owner's Save, 2026-11-17).
- `pr` reads another session's accepted-strays record as absent, with one stderr line, instead of exiting: the raw
  backup is the reference (overhead-s7's fix round).
- council-arms-whole: the Gemini arm delivers in a real sounding. Its prompt asks for the paper as its final reply (a file it
  writes in its copy is deleted unread), a 503 it got past to a whole reply under `status: ERROR` reads as delivered
  (`recovered` in its record) and one that ended the run fails with agy's own error line, never F5's "step type" refusal
  that hid it. Each arm has its own bound (`ARM_TIMEOUT`: Claude and Codex 1800 s, Gemini 3000 s; a caller's `--timeout`
  still wins for every arm), since a real brief took the Claude arm 1,122 s and the Gemini arm 1,774 s against the 1,200 s
  every arm had. That bound, agy's print-timeout, is what emptied the first sounding's Gemini arm; the `write_file` denial
  the record named was not the cause (the landing's review, from agy's own `finished_reason`).
- `list-merge install` and sync register a per-repo keel plan driver beside the list driver;
  `install --check` checks both and respects custom drivers. Keel headers use keel's own reader,
  and an absent or older peer, or a missing driver file, falls back to ordinary text merging
  while a capable peer's genuine conflicts remain conflicts (plan-header-merge).
  Restacking uses `install --check --union-only`, so a custom keel driver does not block it, and rebases keel
  docs by plain text, as GitHub merges them.
  Finish's rebase recounts the branch's own docs against origin/main before pushing (`--recount <wt>
  origin/main`), including identical component blobs an earlier plain merge of main left stale.
  The keel driver carries git's marker size and labels (HEAD, the merged branch) into its text merge, and
  reads only keel's 0 and 3 as its own verdict: any other exit text-merges, keeping both sides.
- `council run --check`: every refusal a run makes before an arm's box (the home, the brief, `--approved`, the run
  dir and its ledger, the commit's tree, and per arm its row, vet, tenancy or vendor fence, seatbelt, user, fences verdict and CLI), with no
  run dir, copy or model call; exit 0 when one arm would start, 1 when none would, 2 refused whole. One arm's gates
  are one function (`arm_gates`) that `run` and `--check` share (principal-preflight, 2026-11-16).
- Overflow runners (runner-overflow): `wharf/ci-runner-overflow` names Linux runner hosts whose runners stay
  stopped until the primaries cannot take the Linux share; `ci-provider --overflow tick` starts them while a job has
  waited 60 s with no primary idle (or none online; an idle primary holds every start for a job of the share's
  labels, D1-A; the fill with no primary online waits for two ticks that read so), one start a waiting job, and stops idle
  ones after 5 quiet minutes, each move a row in
  `limits.jsonl`; `--overflow on|off [--check] [--dry-run]` is the live switch (`CI_RUNNER_OVERFLOW`, else the
  repo's `.github/ci/overflow`, else off); `--runner status` shows each host's role and the runners up. A unit
  counts as the repo's only by its `.runner`; a failed start is skipped 15 min; a runner up but offline counts as
  on its way for one reading; a weekly keep-alive start while quiet, and exit 4 for a registration GitHub dropped;
  `--check` says 4 for another word; no move past an 80 s deadline.
- council-allowlist: `council run|examine` read a confidential scope's repo where the owner allowlisted that scope's
  arms (the owner's revision of the principal tier's D2-B, 2026-11-16): `scopes set SCOPE --council-arm PROVIDER=LOGIN`
  (codex, antigravity; `--no-council` removes it, `check` judges it) writes the scope's `council` key; F1 judges every
  source from one read (judge_scope), the Claude arm passes as Anthropic, a named vendor only on its named login (what
  `account pick` must name), any other vendor refused before its box; a scope with no key, a key that does not read or a
  torn registry refuses every arm as before. `council run --dry` prints each arm's judgement and copies nothing; the
  Receipt names the allowlist. review and fences unchanged.
  The login pin holds on every path the vendor fence names (the guarded list's too) and on each path an allowlisted
  scope holds by name alone (a brief by its repo, wherever its checkout is); `scopes` refuses a confidential scope
  named `guarded`, which reads as the guarded list's mark; `configure` passes `confidential` only where the edit changed it.
- `hooks/carried.py --pull` keeps its copies under `.git/claude/carried-stash/<stamp>/`: the old folder,
  `claude/carried/`, is the carries record's file name, and a primary holding that record died "Not a
  directory" with nothing settled. Copies already under the old folder stay where they are. `--pull` also
  settles an untracked file the ref holds byte for byte (a regular blob, HEAD lacking it): it is stashed and
  removed so the fast-forward goes through; a differing one still blocks, and so does one with its x bit where the
  ref's blob has none. `--pull` settles nothing while another dirty path the ref changes would still block, judges
  one fetched commit for settle and merge alike, fast-forwards even when settling raises, and puts a removed file back
  after a failed fast-forward, a raise or a SIGTERM/SIGHUP. Copies are written before anything is discarded, and one
  that cannot be kept settles nothing. sync.py's whole mode and the plain `<repo> <ref>` form leave untracked files
  alone, as before. Cases in `test_carried.sh` (carried-stash-collision, 2026-11-16).
- The architects' shared body gains `## Requirements` after Goals (a design carries it, a proposal may, research does not):
  the R family in the Legend, the line grammar, `meets:` on the step line, the priority rule and the section's own cap
  (keel-requirements S5).
- The pre-push template lets an agent push `refs/build-intent/claude/**`, a prepared build's saved intent that
  wharf-runs publishes beside the branch so another host restores its brief (overhead-s7 D2-C); never main's, never
  a deletion. A clone takes it at `repos --hooks`. Archiving a branch (sync's prune, pickup) deletes its intent ref
  on origin under a lease, where this clone published or adopted one, and this clone's copies.

- SessionEnd records the owner's HEAD before removing its lock, bound to that session and branch. The landing
  waiter can then use the stop's snapshot even if another writer commits before dispatch returns. A non-owner
  leaves the snapshot alone. Cases in `test_checkpoint.sh`.

- Retained prepared finishes capture a separate accepted-local baseline before fetch/rebase with
  `pr strays --accept-prepared`. All three stray gates validate its session, published preparation,
  original raw backup and prose-only ancestry; later permitted prose additions pass without
  replacing `-raw`. Ordinary curation clears this baseline with `--forget-prepared`.

- Finish captures the accepted local hand-over tip before fetching or rebasing and uses it for
  retained-history remote containment. Permitted later prose commits remain eligible; preparation
  evidence and the original raw checkpoint backup stay separate.

- S7's review fixes: `review-gate` preserves a prepared brief's principal tier through curation and
  later coverage reads, validating the saved intent against its original commit and branch. Unreadable
  matching evidence retains the restriction. Finish's retained-history path checks remote containment
  against the accepted local hand-over tip and keeps the raw checkpoint backup separately.

- `/finish` puts wrap-up, curation and rebase before the last whole review on its local road as well as
  its CI road (framework overhead S7). A prepared build keeps its curated commits when current gates pass;
  coverage snapshots are evidence, and the landing still asks `covers` on its current tip. Later code
  wrap-up precedes a new whole review; narrow rounds and their existing cap rules keep their slice.
- `/finish` step 2 reads `build-review picks`' new `ask` line (framework overhead S13): a `Reversible: yes` pick held by
  its class or its condition goes to the run's skipper as a D-item, committed with an `Ask: <brief>#D<n>` trailer (the
  ask poll's road to a brief's item) and relayed with helm's `bin/ask relay`, the loop ending
  asked on it, never the owner's hold; the run ends on a `⚠ step 1 — review: D<n> asked of the skipper` block, which
  autofinish-run reads as G1r, so helm's stalls read the stop as an ask, never a fix round's card.
  Step 7 reads `cap-action`'s exit 6 (asks alone) as the asked end, and exit 5 always as the cap, any ask relayed.
  The instructions follow D1-C: measured dollar figures and test-line deletes both ask the skipper, with no clearance.
  A mixed fix/ask round finishes curation and its check before committing and relaying its ask brief, then records
  the round and ends `asked`; later wrap-up cannot remove the question from polling.
- `checkpoint.py`'s hand-over block and the `/finish` skill's hand-over step ask keel whether the armed lookout already
  reads the doc's page (`line_lookout_reads`, the test `keel line` makes): when it does, they state that the lookout's pass (every 15 min from helm's ask poll) hails the session on a
  Save, a GitHub answer or new comments, so no `keel sheep wait` is started; otherwise, an older keel included, they keep
  the `keel sheep wait <doc>` prompt (line-lookout, 2026-11-14).

- Name blueprint units steps in seeded-brief guidance and the shared architect instructions.

- `pr merge` and `pr carried` print a PR as `[repo#N (title)](url)`, and the finish skill's held, Carries and
  carried-by lines say it so, the form keel's Stop hook asks of every PR a reply names (pr-lint-templates,
  2026-11-12: a landing's report quoting `merged #N` was blocked once per landing).
- council-arm-users: the Claude and Codex arms take the user road agy's arm had (`fence.arm_user`, one read per arm). The Claude arm's login rides stdin into a trampoline. The Codex arm's road goes to harness as `--arm-user`. `council review` reads the same road, and its box's way is closed at the end like the arms'. `council-arm-user` counts `claude` among the builder names.
- S6's landing review: a principal build keeps both reviews in the small lane, and the path line says when a
  gated path off classes 1 and 2 takes the small lane's one reviewer. Cases in `test_review_lane.py`.

- `/finish` keeps a gated path's cap fix in its own run: follow `build-review`'s `fix-and-review` action, check the
  fix green and run one narrow review over it, then land clean or hold on a finding (framework-overhead S5, D4-C).
  The ordinary `fix-and-land` action and its PR report remain in place.

- council: the Codex arm and `council review` pass `--wait-slot` (`COUNCIL_SLOT_WAIT` sets the bound, 0 turns it
  off, any other non-number refuses the arm), and the record and Receipt say how long an arm waited for a slot.
- ci-provider: `--limit get|set|unset|trial --key check-timeout|ci-share-jobs` (framework overhead S9), the
  adapter behind `regatta limit`'s repository shape: `CI_CHECK_TIMEOUT` and `CI_SHARE_JOBS` as GitHub repository
  variables, written only where check.yml's actual fields read them (parsed with PyYAML, else ruby; shell block
  contents never count), guarded on the raw value the core judged, with a receipt replaced atomically before the
  write and again once GitHub acknowledges it, read back (exit 3 where GitHub does not answer or acknowledged a write
  it cannot confirm; `--no-read-back` leaves that to the caller), a 5xx or transport failure on the write kept as an
  unknown outcome (exit 3), only a 4xx a refusal, and a rollback printed; unattended writes refuse. check.yml's timeout reads the variable, 120 minutes unset. Cases in
  `tests/test_ci_provider.sh --limits`.
- S6's lane combines the base's workflow restrictions with the primary checkout's, including untracked
  settings in a linked worktree. Unreadable primary settings retain full review; the branch cannot remove
  the base's restrictions. Cases in `test_review_lane.py`.

- `review-gate plan` names one reviewer below 100 inserted lines off classes 1 and 2, derived with
  the core's class check from both committed trees and the base's protection. Its docs lane runs no
  build loop; unreadable inputs retain full review, and principal effort and week holds remain.
  The finish skill follows the named agents and the diff's round cap. Cases in `test_review_lane.py`
  and `test_review_gate.sh` (framework overhead S6).
- `repos --branches --classify` and `hooks/branches.py` (`classify`, `classify_line`, `carried_hint`, `archive_proof`):
  each C3–C6 line carries whether `pickup archive --confirmed` would take the branch (`archive would take it (<why>)` or
  `set aside — archive would refuse`), computed from `prove`, `probably` and the shared `carried_hint` while reusing
  `survey()`'s probe and `classify()`'s `carried()` result. Carrier selection keeps archive's existing order, so an
  unrelated binary branch cannot invalidate an earlier valid carrier. Eligibility also checks Git's administrative
  worktree locks and submodule removal restrictions, including when the survey already checked cleanliness; pickup's
  no-force removal behavior stays unchanged. A missing checkout with a matching retained registration (including a
  relative `gitdir` pointer) remains eligible after lock checks without running checkout-only submodule or index
  checks, while an existing checkout whose `.git` file is missing or mismatched is refused (drop-set-aside).

- `sync.py`'s session start heals sessionpipe's control folders through keel's `sheep` `control_heal` (a new
  repo is added, one line says so) where it only printed "run sheep control"; a sheep without it still only
  notes, and `CLAUDE_HOOK_NO_SHEEP` silences both (control-autoadd, 2026-11-14).
- council: `council.antigravity` in `settings/models.json` moves from `gemini-3.8-flash-high` to
  `gemini-4-carbon-high`, its condition met on 2026-11-10 after two `agy -p` calls on `agy 1.5.5` answered on
  `gemini-4-carbon-high` in 11 s and 31 s (carbon-arm). Cases in `tests/test_council.sh`.

- `--runner check`'s cases list `/home` and each walked folder through one reader that tries an interrupted listing
  once more and says one that does not list, never a crash: a launchd runner job's read of a Mac's autofs `/home` met
  `InterruptedError: [Errno 4]` and crashed every run of the suite's case (main's nightly 2026-11-11, part 3). A
  `/home` that does not list fails its case, saying why; a walked folder that does not (the container's own `/root`)
  is named on a `note` line, the socket verdict kept. `RUNNER_CHECK_HOME` stands `/home` in for a test, and the
  suite's cases stand in listings the OS interrupts or refuses (nightly-red-1111).
- checkpoint denies an unattended run (Claude's, or a vendor's through vendor-hooks) a `.sh` suite of the check line
  that the PR's CI runs (share.sh's line, or `.github/ci/line`, read from origin/main as `check` reads it), pointing
  it at wharf-runs' `check --ci`; commands CI does not run, `bash -n`, a single case file and every attended session
  pass (ci-line-every-repo, 2026-11-11: a build had run a suite by hand on the laptop at load 436).
- checkpoint's `simple_commands` reads a shell's `-c` cluster as main did, bar long options: a long option holding a
  `c` (`--norc`, `--noexec`, `--rcfile`) no longer takes the next word as the payload, while zsh's `-1c` still does: `bash --norc -c 'git push'`
  is judged as the push it runs, where main judged the word `-c` (ci-line-every-repo's review).
- check-linux.yml's `gather` job may read pull requests (`pull-requests: read`, job level, no write; the `trigger`
  holds the same grant for ci-linux-scope S5's label read), so a run cancelled because its PR moved on posts nothing
  and the newer head's run reports; until now the private token's read of `/pulls/<n>` came back empty and every
  superseded head got a red (runs 42953733460 and 42928423789, 2026-11-11). A cancel on the live head, or a refused
  PR read, still posts failure; a read that answers no JSON now does too (it ended the step under `bash -e` and left
  the trigger's pending for good) (ci-linux-scope S9). Cases: `tests/test_ci_provider.sh`, check-linux.yml's gather.
- `--runner check`'s socket walk passes a link by, its target never read (os.walk's `is_dir()` stats it; a Drive link
  in a Mac's `/tmp` likely held the suite's case to its 120 s timeout in main's nightly 2026-11-10, inferred, not
  reproduced); the verdict is unchanged.
  `RUNNER_CHECK_ROOTS` stands the roots in for a test, and the suite's case walks stand-ins.
- `pr carry --scope <cmds>` (ci-linux-scope S2): the Linux trigger's carry keeps the last green across paths whose
  lines differ where this pr's own tree's `check_scope.py` SKIPs every command of the list (`share.sh linux-cmds`,
  the base's, in check-linux.yml's judge worktree): a landing's re-push that dropped its hand-off brief, or changed a
  doc, runs no Linux suite. Never silent: a `.github/`, `modules/` or `.claude-plugin/` path, `check_scope.py`
  itself, a path a file under `modules/` names (a script a suite runs from `docs/`), and an empty list; the CARRY
  line names the paths it carried over, first. The Macs' carry (check.yml) passes no `--scope` and is unchanged.
- tend: the transcript mirror (embark 2026-11-02 D6). A bare `tend` first pulls every host the new
  `wharf/transcript-mirror` key names into the config dir's `wharf/transcripts/<host>/` (one rsync per host over
  ssh, `-rt --delete`, never `-l`/`-L`), and `tend --mirror` runs that step alone for the clock's hourly script job.
  Only the transcripts week-digest reads are copied, and every confidential scope's folders are excluded first by the
  core's `mirror_filters`. A torn registry pulls nothing. A folder fenced since the last pull is removed, never
  through a link. A link on the mirror's path, or one of its layers, refuses its host. An unreachable host, or any
  error the mirror meets, is a WARN line that never fails a bare tend. `install.sh --schedule` hands the hourly job
  to the clock. rsync joins the Linux images (ci-provider's runner image, linux-local's) and the hosted runners'
  install. Cases in `test_tend.sh` use the real rsync over a stand-in ssh where rsync is installed.

- `repos --branches --classify` names a probably-launched branch whose plain three-way merge into main is clean and
  changes nothing `noop`, and `--reap` archives it under the C1/C2 guards; it read as C3 for good before. A carried
  branch, and R8's whitespace-only one, stay C3; a noop a guard holds says so on the plain line.
- The finish skill's verifier writes `class: A|B|C|D` after each verdict, and its loop names the bar
  (`wharf-runs/build-review-bar`, review-economy S1): confirmed findings all below it end the landing's loop clean.

- ci-provider's suite: its runs of the runner check's cases name each one that crashes or times out, with its traceback
  or what it printed, the rest still run, each report again at the end, and the block prints its output on a failure
  (cgroup-case-red): main's nightly crashed there on two runner Macs with only rc 1 in its log, and the walk's link fix
  above is inferred, so a next red names its cause (TODO.md [cgroup-case-red]).
- council: F7 reads what the Gemini arm's own user wrote as that user (the core's `read_arm_file`), and a crash that
  fails an arm names where it raised in run.json, `(at <file>:<line> in <function>)`, council's or the fence's own frame
  first (council-agy-log). principal-s7's bench lost a SUCCESS paper to a PermissionError on agy's 0600 `cli.log`;
  where that raised is not known yet (not reproduced off the Mac it ran on), and the next one will name it.
- The finish skill's machine closing passes `FINISH_WORKTREE` to `lander armed --worktree`, so a repo whose roads
  are dead ends on the owner's 🛑 line (stuck-ships S3).
- ruff and shellcheck in `bin/quality` (code-quality S3, D1-A and D4-A): ruff's
  `--select F821,F811,F841,F504,B006,B008,B034,E722,PLE --target-version py39` over every Python file under
  `modules/` in both modes (HEAD's blobs in a diff, the tree in `--whole`), and shellcheck's errors and SC2319 as a
  ratchet on the change's shell files (no rise per file; a renamed file's base is its source); `--whole --base auto`
  (the core suite's call) reaches that ratchet in the Linux share, and `--shellcheck-all` reports the whole tree for
  the twin's nightly, never failing. A new `noqa` naming the select's codes or a new `shellcheck disable=` prints as
  WAIVER, and fails without a reason of three words. Both binaries are pinned in `settings/tools.json` (version, and
  per platform the release asset's URL and sha256), found in the tool dir (`QUALITY_TOOLS`, else the config dir's
  `tools/`) and then on PATH; a missing one fails where CI's `linux-tools.sh` ran (`LINUX_TOOLS=1`, exported by each
  Linux suite step beside its PATH line) and prints `SKIP` anywhere else. `quality --fetch-tools <dir>` fetches them
  by sum (`linux-tools.sh`; the twin's nightly step), and `hooks/sync.py` fetches ruff on a Mac at a session start
  into the config dir's `tools/`, detached, a failure said once.
- `bin/quality` and `lib/qualitylib.py`, the code-quality gate (code-quality S2): a diff ratchet of eleven metrics
  against the change's merge base (fails on a new broad handler, broad-and-silent one, call without a deadline,
  function over 100 lines, path load or `git()` wrapper, and on a file crossing 3,000 lines; reports specific silent
  handlers, pasted suite helpers, an old giant's growth, unannotated functions and `load_module` calls), the trap lint's
  19 rules from both prototypes (each naming its AGENTS.md trap by lead words), `/bin/bash -n` on the change's shell
  files, and a bullet added under AGENTS.md's Traps held to a `rule:` or `prose:` line. A legitimate hit takes
  `# cq: <rule> <reason>`, on its line or its heredoc's opening line, printed as WAIVER. `--base auto` reads a session,
  a pull request's merge commit and a shallow checkout (hard rules only); `--whole` is the core suite's call.
  In the check line beside `todo-md lint`. Cases in `test_quality.sh`.
- checkpoint's push guard reads the `/move` marker three ways (`push_marker`): a marker it cannot read, or a
  checkout whose git dir lookup raises (a git call that timed out), now refuses the push with the error in the
  reason; a checkout git finds no git dir for is allowed, as on main (git refuses it); writes keep reading such a
  marker as none (code-quality S1).
- The finish skill's unattended review loop runs one narrow round past its cap where `build-review narrow` grants it
  (the capped round's findings all fixed, its check green): its reviewers read only that fix's slice, a clean round
  lands, a finding keeps the cap.

- The finish skill's step 1: a `build-review round --phase finish` that exits 5 is a `Redesign?` (rabbit-holes S2):
  `build-review redesign … --phase finish` writes the item, the loop ends `diverging` and relays it, with no fix round.

- The architects' shared body (and so `sr-architect`, `principal-architect` and sextant's `sounder`) teaches the
  D-item's trade-offs table, `| | Gets | Costs or risks | Outcome when |`, under the options and above `Reversible:`;
  the finish skill's fix-round D-items name it (d-tradeoffs, 2026-11-08).

- ci-provider's host-write scan no longer reads a document the check line names (`.md`, `.txt`, `.json`, `.yml`…)
  unless it may run: executable or `#!`, after an interpreter at a command's start, or in a check command holding a
  substitution, an `eval` or a pipe into a shell; every other named file is read as before. A `sudo` in
  TODO.md's prose no longer makes the pick refuse the self-hosted lane, and `--to self-hosted` no longer prints it
  (pick-prose-scan, 2026-11-07). Cases in `test_ci_provider.sh`.
- Keep the no-core checkpoint fixture outside temporary directories' inherited git markers; its Edit is only a hook payload and writes no file.

- `pr stuck [--json] [--dry-run]` reads ready agent PRs on the repo's one yard (else the laptop), reports
  required reds by source and requests local DIRTY re-finishes for the tick. List conflicts stay with
  `pr restack`. Unarmed heads rerun only a non-skipped automerge workflow, through the lander's rerun cap;
  held PRs and live runs get no action. Protection contexts come from the repo's file, now excluded from
  autofinish. Offline cases cover the real cap parser/store, check history, trigger grace and dry restack.

- Drop `physical:` from project templates, finish guidance and agent instructions; dnd landing checks no longer require the field.

- The finish skill's step 4: an unattended finish runs `keel landing --mark` once before it refuses an
  open step, so a step the build did and reviewed clean but left unmarked no longer stops the landing at
  G4 (stuck-ships S6).
- A finish's closing line follows who owns its next move: the lander only after `lander armed`
  succeeds, a successful skipper relay, or the owner with the external-finish command. Session
  status names the lander separately from work running in the session (stuck-ships S7).
- `.github/ci/share.sh`'s `macos`, `rest` and `whole` run their commands at once, at most `CI_SHARE_JOBS` at a time
  (a repository variable check.yml passes; unset: 2, `1`: one after another, streamed, as before), each command's
  output printed whole and in the line's order once it ends, the verdict and summary as before; a cancelled share
  stops every running command's tree (mac-share-speed, 2026-11-06). Cases in `test_ci_provider.sh`.
- `/finish` step 5 removes any `<brief>.save` sidecar left by `pickup seed --save` beside `<brief>.review`
  (rabbit-holes S5).
- ci-provider's pick: a self-hosted lane may carry `share_runs_on` in `ci-lanes.json` (mac-share-lane, 2026-11-06), the label
  list it writes to `CI_RUNS_ON` while `CI_LINUX_ELSEWHERE` is on, so the PR check's macOS share can run on a runner Mac with
  no desktop session (no `browser`); off, or with no field, it is `runs_on` as before, and `CI_RUNS_ON_FULL` is never the
  pick's. The share's flip moves `CI_RUNS_ON` in the same pass (logged with `share`, and the restoring call); the runner
  check judges the list in force, and a lane whose share labels no online runner carries has no runner while the share is on.
  A flip to off moves `CI_RUNS_ON` back to `runs_on` before the share's own write, and leaves the share on when that
  write is refused; an unread share keeps the list in force; the share labels go only to a split-form check.yml whose
  `CI_RUNS_ON_FULL` holds a label list (a push takes those) and whose `needs` they meet; the PyYAML probe reads the
  python3 a job runs (the runner's `.path`) (the landing review).
  A runner Mac's probe reads whether the login's python3 imports yaml: install names a missing PyYAML with a warning, and
  `--runner check` with a Mac's labels refuses while it is missing (wharf-runs' pickup suite writes YAML blueprints).
- ci-provider's status reads a repo's own `${{ fromJSON(vars.X || '["self-hosted",…]') }}` runs-on (a JSON label list as
  the default; an overlay repo's `suites` job since coding-ci-linux): the variable's labels when set, the default's when unset,
  so `no online runner labelled` warns again there, once per label set, beside a literal job's (ci-provider-fromjson-list,
  2026-11-06). Every other verb still holds that form as a hand edit.
- review-gate's principal route picks as a finish, with the receipt, so it names the login a landing started on under
  lighthouse's `week-max-finish`; `plan --phase build`, which a build round's prompt passes, keeps a plain pick
  (finish-ceiling's landing review, 2026-11-06).
- `checkpoint.py` pushes mid-turn (run-push-midturn): a Bash or write call's PreToolUse on a claude/* branch origin has (an
  upstream, or the remote-tracking ref of a `--no-track` branch) and with commits origin lacks starts a detached `checkpoint.py push … --spaced` once PUSH_EVERY has passed, so a long
  turn (an unattended run is one) is on GitHub as it goes: on the side ref `refs/wip/<branch>`, forced (it holds the
  newest head only), never the branch (D1-B, the owner 2026-11-06). A rewrite after it (an amend, a rebase) strands
  nothing, no PR, automerge or CI hears of it, and no branch scanner reads it as work; the branch, its `pushed`
  marker and the Stop's paging of the answer docs are as before. Every repo's pre-push template (and the knowledge
  variant) lets an agent push `refs/wip/claude/**`, never a deletion; a repo whose copy predates that refuses the child,
  once per HEAD in `push.log`: `repos --hooks` and the overlay's `bootstrap.sh --hooks` refresh the copies. New verb `checkpoint.py push <worktree>`, which dispatch runs before a lifetime end; a refused push
  names its `[rejected] … (non-fast-forward)` line, "not forced", instead of git's last hint line. One push of a
  checkout at a time (`push.lock`): a push that cannot have it steps back rather than push the same ref beside another,
  and the Stop's or SessionEnd's step-back leaves a detached verb to push the rest. `push --end`, the run's end, holds an unheld
  ready PR back too (a run ended unfinished has a half-done head), and both fail closed when GitHub does not answer;
  the HEAD it held is kept in `end-held` (GitHub not answering included), so the SessionEnd its SIGTERM sets off, a
  detached verb, a later Stop at that HEAD, sync's push of a dead run's leftovers (kept local) and pickup's /move
  hold it as well, and an `--end` refused before it judges the PR keeps an earlier hold; the refusal names the way out (a `hold` label or a draft, then `push --end`, or a new commit).
- A fleet node's runner login from one line (node-runner-user, 2026-11-05): `bin/runner-user`, run as root on a Linux node, makes or repairs the sudo-less login a runner runs as beside the node's sessions (the packages, its own group, subordinate ranges computed past every existing line, linger, CPUWeight 20 on its slice, one ssh key) and fails on a wall that is down: the login listing the node user's home, or `sudo -l -U` allowing it anything. A second run changes nothing. `ci-provider`'s refusal of a Linux host that lacks them names the script and its `scp` + `ssh -t … sudo` line in place of the list of steps; a user namespace, which the script does not give, is still named in full.
- `pr hold` (check-ci-default's landing review, 2026-11-06): labels this branch's PR `hold` as build CI's own, with check_ci.py's
  marker and ownership note, through the token, so an unattended `/finish` re-landing a ready PR holds it before its push
  (it may not call `gh`); an owner's unmarked hold is kept and nothing claimed. Step 11.2 names it.
- A Linux runner's image carries `lsof` (runner-lsof, 2026-11-06): `RUNNER_CONTAINERFILE`'s apt line names it beside procps,
  as hosted ubuntu ships it (pickup's `ide_windows` finds a VS Code window by its listening port: 19 `test_pickup` cases failed
  on a runner without it), and `.github/ci/linux-tools.sh` checks `lsof` and procps (`ps`, `pgrep`) with the other tools, so a runner whose image
  lacks either fails at setup naming the package (a hosted one installs it). A runner takes the image at its next
  `--runner install`.
- A Linux runner's berth parts (free CI S6, docs/free-ci-2026-11-03.md, 2026-11-04): the image is ubuntu:26.04, hosted
  ubuntu-latest's release, by its index digest, its packages upgraded at each build, procps added and the base's own login
  gone (the runner keeps uid 1001); the container is capped by the new live limit `wharf/ci-runner-limits` (modules/wharf/limits,
  `cpus=3,memory=12g` unless set; `--runner limits` is its trial reader), fitted to the host's cores; a user timer rebuilds
  the image weekly with no cache, its kept tarball checked against the pin first, and remove takes it away;
  `--runner check` runs the isolation cases in a container of the image with the unit's options: no /home, no mount but the
  state volume, no socket, no gh or claude config, no capability, cpu.max and memory.max at the cap, none of the host's TCP
  listeners on any of its addresses and not 169.254.169.254:80 reached, github.com:443 reached.
- A dedicated Linux runner host may hold more than one runner (2026-11-05): `<ssh alias>:<N>` in
  `wharf/linux-runner-slots` lets `ci-provider --runner install --instance 2..N` add one beside the first, each its own
  name (`<name>-<instance>`), unit, image and state volume; the host's script counts the other runner names (units,
  registrations and reservations as one set) against N. One stays the rule wherever no line names the host, as beside a
  node's sessions. Install and remove refuse a name another registration holds (a unit or volume alone included), and
  install refuses a second name from a repo whose directory registered one, each before minting a token and again on
  the host; a first install reserves the repo and name before registering, so its owner can retry or remove a failed one.
- `/finish` checks its curated, rebased tip through the PR's CI, with the final review in
  parallel, then releases only its tool-owned hold. Local inputs and live checks stay here.

- `pr ready` carries build CI's hold ownership through curation and releases the label, while
  an explicit `--hold` replaces it with a hold the landing keeps.

- Every scope has its VS Code workspace with nobody running `scopes write` (2026-11-03): `sync.py` runs
  `scopes write --from <the session's primary>` detached at each session start, so a scope added to repos.json gets its
  file at the next start on each Mac and a scope's file follows its repos (one had missed three).
  `--from` writes every open scope and a confidential one only from a session under one of its own
  folders (the fence; never by a slug in the path), moves no retired file, and waits up to a minute for
  another write's lock (giving up leaves the record as it was). What a run refused — a failed run included —
  is kept in that repo's git dir and said once at its next start there, and a fault naming a confidential
  scope the session is outside reads as one line naming none of it, so no confidential scope's name or
  refusal reaches an open session. `REGATTA_SCOPE_FILES=off` (or any value but empty or `inline`) skips the
  step (the knowledge layer's hook suite sets it), `=inline` runs it in place; `--from ""` is refused.
  `write` puts a file that lands inside a git checkout into its `.git/info/exclude`, once; asks VS Code
  which files are open only when one would change; and refuses an option it does not understand.
  A run takes the lock before it reads the registry; under `--from` a scope is open only when its flag is absent or
  false, and a fenced scope whose repos do not read refuses the run in one line naming nothing; a host with no
  registry skips the step.

- `scopes configure` validates every selection before saving the registry in one atomic write. Opening a
  scope with a sheep block reports its refusal and leaves all selections unsaved.

- `scopes set SCOPE --sheep-publish pages|all --sheep-team SLUG` writes a confidential scope's publishing
  policy and Team; `--no-sheep` removes them. `scopes check` refuses a block on an open scope, an unknown publish
  mode or a missing Team. Opening a scope with a block requires removing it in the same write.
  It fails, too, a scope carrying a block whose member is guarded (by name or by a guarded folder it lies in),
  shares its folder with another registry name, or lies inside another confidential scope's paths: the core's
  `scope_sheep` never gives a guarded member the Team, and cannot judge the other two at run time, granting when
  the registry places them alike (`sheep_faults`, folded as the hook folds; a guarded name with no folder here is
  a note; docs/sheep-scope-rule-2026-11-07.md S2).

- The pre-push template lets an agent push `refs/build-review/claude/**` beside `refs/heads/claude/**`, never a
  deletion: wharf-runs' `build-review` keeps a claude/* branch's review-round count on that ref (rabbit-holes S1's fix
  round). A clone's copy takes it at `repos --hooks`; until then its rounds count on that host alone.

- `council` (agy-own-user, the landing review's fix round): a verb writes under umask 077 (run.json, brief.md, the
  phase folders the runner's alone); the way to the arm's box is taken off again once the verb's arms are done
  (`drop_boxes`); `drop_box` reads the road from `box-user`, never the record, so an arm that failed before its box was
  shared is the runner's; the sudo kill runs only while the group has a member left (`group_left`). `council fences`
  keeps its verdicts per road (`agy` and `agy@own-user`: `fence_key`), so a held run as the arm's user never clears the
  runner's broken one (a road with no verdict of its own takes the other's broken one), and its home cases count the OS's "Permission denied" on the user's road alone (`_os_denied`).
  `council-arm-user` (new): the arm's dedicated account made or checked as root, its sudoers rule to it alone, never a
  builder host's account, and only an account and group it made itself (their full name), never an admin's or a system group.
- `council fences` (agy-own-user, build review round 2): the home cases (an existing path's and a missing one's) hold on the OS's own "Permission denied" too, as the arm user meets it before the seatbelt; it had judged that road's agy fence broken and refused every later agy arm.
- `council` (agy-own-user): the Gemini arm runs as its own macOS user where the core's `regatta/council-agy-user`
  names one (`fence.arm_user`), the OS's wall beside the seatbelt; a timed-out arm's processes are killed as that
  user (the runner's killpg reaches only their sudo). run.json's `user` and `own_user`, a Receipt line and a `ran as`
  row in `council fences` say which user each arm ran as.

- The worker briefs hand a completed build's landing to the parent or dispatch: no D-item or question asking to land its own branch. A missing step stamp is named as owed for the landing's PR.
- `pr restack` widened (restack-clean-overlap, the owner 2026-11-04 on #434: "figure out how to make resolution of
  trivial conflicts like that automatic and not rerun the CI"): a ready DIRTY PR restacks when git's plain merge
  conflicts in list files alone, so a path both sides changed in hunks that merge clean (#434's README and
  `limits`) no longer refuses; a both-sides path with a merge attribute other than union on a list file does, and
  a plain-merge conflict names its file. `.helloworld/allowlist.txt` is a list file with no merge attribute (a
  plain merge conflicts there; union revived a path main took off the list, the review's probe): `restack`
  settles its conflict with list-merge's new set merge (a path either side took off stays off, none listed
  twice), and asks for the clone's list-merge driver only where a union file needs it. `pr carry`
  compares, per file, the added and removed lines in order, mode lines included, as bytes, ignoring context and
  hunk positions, in a file that is exactly a clean three-way merge of the PR's change onto main's copy (a
  hand-resolved conflict and a moved line are refused, the review's probes); otherwise the same entries at both
  heads and forks, as before. A path the allowlist would list twice refuses. Merge attributes are read at
  main's tip and the PR's head. The red road: a ready PR whose required check's run was made before main's tip
  landed (the run's `created_at`, which a rerun keeps) is restacked onto main to a new tip, never rerun, once a
  push of the PR's own, and a head-tested status (check-linux) red on a head behind main likewise; one that saw
  main's tip gets `rerun-failed-jobs`, once a run, a refusal said on the PR. Each mark
  is written before the act it bounds, a failed push's source tip included. Nothing moves while a required check
  or its rerun runs, a cancelled run is never red, and a run whose making will not read waits. The checkpoint hook denies `gh pr ready --undo` (and the GraphQL
  `convertPullRequestToDraft`), naming `pr restack`. Suite: `tests/test_restack.sh`, `tests/test_checkpoint.sh`.

- `council run` asks each arm for a complete design on the pen's mandate, not a position paper, and `council
  examine` for an agreement round: what each arm adopts from each paper, and its stand where they disagree (concede,
  hold with evidence, or a compromise), then what only the owner can decide (the principal tier's revision of
  2026-10-30, under S4: "the other 2 models should design as well, not just consult. then they try to agree").
- `scopes set SCOPE --yard HOST` (scopes-node-yard): a confidential scope's own node is a yard too (the core's
  `scope_yard_hosts`), judged with the flag the same write leaves, so `scopes set SCOPE --yard <name>-agent` passes
  on the Mac holding the node's folder and on the node itself; an open scope naming a node, another scope's node,
  the shared node and a host nothing knows are refused, each said why.

- `pr`'s re-judge reads `--by lander` as `handed` (`handed_held`), and as a mode launch when it carries a mode flag in
  `land_by` (stuck-ships S1).
- `principal-architect`'s Receipt bullet names its completion line (`Completion: **<state>** — <why>`), a flagged
  judgement, the council's rows taken as given, and `keel lint --strict`'s principal rule; test_council.sh runs
  sextant's `bin/principal` on its stand-ins (off macOS: every arm refused, the Receipt saying so; on macOS: a paper
  and a critique per arm that answered).
- `pr restack <N> | --all [--dry-run]` (dirty-pr-rebase, the owner 2026-11-03: "We should have a tool for that now
  that resolves in finish"): a ready claude/* PR GitHub marks DIRTY only because main appended to TODO.md or a
  CHANGELOG.md is rebased onto origin/main in a scratch worktree with list-merge as the clone's driver and pushed
  with `--force-with-lease` on the PR's head, so automerge lands it. Pushed only when every path both sides changed
  is a list file merged as union, the rebase is clean, those files hold no conflict markers, `todo-md lint --base`
  passes and a CHANGELOG's Unreleased stays first; else the finding goes on the PR, once a tip. Never main, never a
  merge. `pr carry <before> <after>`: whether a push's patch is the previous head's bar the lists, which check.yml
  and check-linux.yml read to keep that head's green instead of the whole line. Suite: `tests/test_restack.sh`.
  Its review rounds: only PRs opened by the token's own login or the registry's `machine_account` (a collaborator's
  claude/* PR is theirs), never while the head's checks run or are red (a push would cancel them), merge commits
  refused, the rebased patch proved by `carry_verdict` before the push, tree entries compared (mode and type) with
  `-z` names; the workflows judge with the base's copy of `pr` and the newest `check` run. The landing review's: a
  PR labelled `hold` is left alone, a head no workflow ever ran on (GitHub runs none on a PR that conflicts) is
  restacked rather than waited on for good, and an unreadable `check-attr` refuses rather than reads as union.

- `ci-provider` on a Linux host (linux-runner, 2026-11-04; the owner: "can the node help with linux checks as
  well?"): `--runner install|status|remove --host H --name N --labels self-hosted,Linux` installs actions/runner's
  linux-x64 or linux-arm64 build (v2.338.0, size and SHA-256 pinned as the osx ones are) in a rootless Podman
  container (D1-C, the owner: "container"): an image built on the host over a digest-pinned Ubuntu (`ubuntu:26.04` since free CI S6) with
  the suites' packages and no sudo, a quadlet user unit that runs one job a container (the listener's `--once`) and a fresh
  container for the next, no host mount, socket, credential or capability, the registration alone in a named
  volume mounted read-only (and judged there, so a lost volume registers again), at `CPUWeight=20` beside the
  sessions' user units at 100 and `Nice=10`. The entry runs the listener itself and reads its exit: a refused
  registration, a session conflict or a retired version stops its unit (`RestartPreventExitStatus=3`), any other
  exit retries in a fresh container, and SIGTERM reaches the listener. An install re-registers a runner GitHub no
  longer lists. The runner never updates itself, so its pin is bumped within GitHub's 30 days of a newer release. No sudo on
  any road: what the host lacks (podman, uidmap, a user namespace with subordinate uid and gid ranges, slirp4netns,
  linger, the user instance) is
  refused at the probe, each named as the owner's step, before a token is minted. One runner a host (a further
  instance, or another repo's runner or unit there, is refused), registered by its capabilities in
  `wharf/ci-runner-caps.json` and never a label of the host's own, the token on the container's stdin only. The
  probe's `uname -s` must agree with the labels. It routes no check.yml variable: the pick does, for
  check-linux.yml. The runner script reads a size by `wc -c` and a digest by `sha256sum` or `shasum`, so macOS and
  Linux share it.
- The pick's self-hosted Linux lane for the Linux share: an Actions lane whose `runs_on` labels name Linux and whose
  `projects` names the repo with `actions`. Judged by its runner, never a budget: online, it is taken before any
  hosted lane, moving `CI_LINUX_TARGET`, then `CI_LINUX_RUNS_ON` (the `suite` job's runs-on, which check-linux.yml
  now reads, `ubuntu-latest` while unset), then `CI_LINUX_ELSEWHERE`; with no runner carrying its labels, or one
  offline more than a sweep (20 min, three readings of the desk's 15, counted from the first offline sighting the desk's `--apply` keeps in
  `ci-share-runners.json`), the share takes a hosted lane with month left, `CI_LINUX_RUNS_ON` back to its image, or
  goes off. A move back waits an hour, as between CircleCI orgs. A public repo, or one running fork PRs' workflows,
  is never given the lane, nor a check-linux.yml that reads no `CI_LINUX_RUNS_ON`; a value no `suite` job can read
  (a bare word) stands on no lane, so the pick rewrites it. The lane is never check.yml's: the runs-on pick skips it.
- The finish skill's unattended loop (landing-fixes-in-run, the owner, 2026-11-03: "why isn't the fix round part of
  the build?"): when step 1's review finds S1, S2, S? or WRONG items, an unattended `/finish` has them verified by a
  fresh `reviewer-high`, fixes the real ones in the run — a choice by the verifier's `➤ Recommended:` pick when
  `build-review picks` says `take` (Reversible: yes, no conditional pick, none of keel's held classes, a
  `physical: none` repo), written `Taken unattended (the landing by <by>, <date>): <pick>` in the report and the PR
  body — checks, records each round with `build-review round --phase finish` (the build's verifier and cap) and
  lands. It stops only on a `Reversible: no`, unmarked or held choice, or the cap; then it commits the fix round's
  brief and its Do this now dispatches that round at the landing's own priority or `high`, never a plain `normal`
  build. test_review_gate.sh checks that every `build-review` command the skill names is one the landing's allow
  rules let it run.
- `council fences` (the isolation design's S5): the monthly re-probe. One research turn per arm runs the H probes'
  nine commands and one request for a tool its start took away, each judged from the CLI's own log and printed as a
  table, a column per arm; `codex features list` diffed against the pinned list; each stream's step names judged
  against the start's lists and what agy offers against the last run. An arm a case broke is refused by every later
  council verb on this Mac until a fences run holds, row C named as the way out. Off macOS every arm is refused.
  The verdict is the CLI's (antigravity-claude follows antigravity; a broken arm of a CLI wins over a held one in the
  same run); a case counts only as asked, never batched with another, every run of it judged; a timed-out arm's
  log is still read; an arm not judged exits 3; a verdict file that does not read refuses every arm. Every copy
  also loses its `.mcp.json`.
- node-road (2026-11-02): the pre-push template reads its refs from a pipe, never a heredoc, and
  fails closed: under macOS's bash 3.2 a heredoc is a temp file, and in a sandbox that cannot make one the old
  loop never ran and every push passed. `repos --hooks` carries it into each clone.
- `/finish` step 1 off a Mac (node-lands round 1, carried by node-lands-base): the macOS-only suites' `not run on this
  host` lines are the check passing, and a publish gate with no word list is a failed check, never a skipped one; the
  host name is `hostname -s` there.
- sync: a landing whose last `autofinished` line is a stop and whose PR into main merged after it gets a
  `launched <branch> #N` line, once (`settle_landed`): helm's stalls raised such a branch for good, 83 of them
  settled by hand on 2026-10-31. Only a branch whose GitHub copy the fetch pruned is asked (TODO.md [arm-yard]).
- `bin/list-merge`, git's merge driver for `TODO.md` and `CHANGELOG.md` (todo-driver, 2026-11-02; the owner: "apply
  this to release notes as well"): by item, three-way, so a done stands when main appended, a line stays under its
  item, a CHANGELOG line stays under `## Unreleased` when main cut a release, and two edits of one item stop as a
  conflict around it alone; any other union file, a file it cannot judge, or a result that lost an added line
  merges as union, and so does a result whose line counts differ from a three-way merge's. It is each repo's
  own `merge.union.driver` (`list-merge install <repo>`, the main checkout's copy, never over a driver the repo
  set), so `.gitattributes` keeps `merge=union` and anywhere without it (GitHub, CI) merges as before; sync.py
  installs it in each repo it tends. Replayed on main's last 387 list merges: 366 exact, 17 the same lines in
  another order, 3 placed elsewhere, 1 a true conflict, none lost; of about 64,000 fuzzed merges (section placement
  only) 3 placed an item worse than union, each a release cut with a new section on both sides, 1 of the
  12,000 after the last fix round.
- `todo-md`: `lint` wants `CHANGELOG.md merge=union` where a repo has a CHANGELOG.md, and `migrate` writes it; a
  list ending on `and <n>` keeps its last number; a bare `TODO:` before `item <n>` is a code comment; an id in a
  fenced example is never done; a handoff brief may cite the item its own branch did; a module's templates and
  skills are not judged against this repo's list; `check-id <id>` says whether an id may name a new item. check.yml's
  line runs the lint, so a docs-only pull request is judged too.
- fork-read-token (2026-11-02): the fork-PR setting and the runner list, both answered to repo admins only, are read
  with `WHARF_READ_TOKEN` when the gh login cannot (`gh_read`; the desk's machine login refused the Mac lane on every
  pass). ci-provider pops the variable at its start, so no child inherits it; the token serves those two reads, as
  `GH_TOKEN` on that call alone; unread by both is still a refusal.
- `/todo`'s items are unnumbered, each with an id cited as `TODO.md [<id>]` (todo-ids, 2026-10-31): `bin/todo-md`
  lints the shape (an item without an id, a duplicate id, a numbered citation, a live file citing an id
  `TODO.md` lacks, no `TODO.md merge=union` in `.gitattributes`), lists, deletes an item by id and migrates a
  numbered list. The union line is what lets two branches that each append an item merge: without numbers two
  appends still conflicted; `lint --base origin/main` (the core's check passes it) names an item done on main that
  a union merge brought back, judged from the merge-base so a branch merely behind main is not. The template's `TODO.md` and a `.gitattributes` take the shape, and `/new-project`
  copies the latter.

- linux-on-actions (2026-11-02): the Linux share may run on GitHub's hosted ubuntu. An Actions lane in
  `ci-lanes.json` names a repo's share target `actions` in its `projects`; while it does, it alone runs the
  share and the CircleCI lanes are read and said, never chosen (with it out, the share goes off). The variable is
  `CI_LINUX_TARGET` now (was `CI_CIRCLECI_PROJECT`, never set on GitHub; an old log row of it is no runs-on flip).
  main's requirement is read from the branch first (any reader) when it lists checks, else the protection
  endpoint (admins only): the desk's 404, logbook #6. The Actions matrix runs only the suites a PR reaches
  (`share.sh linux-ids <base>`).

- `sr-architect`'s description says its effort is its frontmatter's `high`, and that a parent passes `effort` on the
  Agent call only when the owner names one or for the escalation re-run (xhigh-warning, 2026-11-01: a parent passed `xhigh` on three calls).
- `review-gate skipped --why TEXT [--base REF]` logs a landing whose review `/finish` skipped: `phase` finish, no
  agents, no `diff` or `models`; it asks `build-review covers` first and logs nothing on a no. A merge's line names
  the commit it reviewed (`head`). `/finish` asks `covers` again after step 11.1's rebase. `/finish` step 1 asks `build-review covers` first and skips its review on a tip the build's own
  loop reviewed clean (TODO.md [second-review]'s D1-B, the owner, 2026-11-02).
- `review-gate merge --phase build|finish` marks its log line as a build round's or the landing's (TODO.md [second-review]); `/finish`
  passes `finish`. A line without it, written before, reads by its time as before.
- `review-gate plan`'s principal hold routes (the principal tier's S6): with the week holding the top tier, it
  asks lighthouse's `account pick --repo <repo>` and says spawn here (this session's login has room), run the
  review from the login it names, or wait for the reset each reason names (no login has room, each one's reason
  said); a login account could not read is read once more, a minute on, then needs `account check` (a tenancy
  file that does not read: `account refresh --force`); the JSON's `principal.route` carries it. Pick's own
  room, not `--room fable`: /finish spawns both reviews on Opus, so a login without Fable room is a route, and an unread primary runs as for any pick, said as
  unread (`principal.route.unread`). A reviewer a project puts on Fable is outside the route: /finish stops on it. No answer (no lighthouse, no registry) keeps the plain advice.
  `$REVIEW_GATE_ACCOUNT` names another `account`, for tests. /finish step 1 reads the line so.
- The architects' shared body sizes a step by the block rule (trim S4, 2026-11-02): the longest run of consecutive
  work inside 300–999 expected code lines and one module's suite, cut at any owner answer, live deploy or
  `autofinish_exclude` path; under 300 merged with a neighbour, over 1,000 split; each step line carries
  `· lines: <n>`, which `wharf check <doc>` reads. architect, sr-architect, principal-architect (and sextant's sounder).
- `bin/council` records each CLI's own `--version` as its arm starts (the isolation design's S4, finding 15), read
  once per binary outside the box with no model call: per arm in run.json (`version`) and one line of the Receipt;
  a `--version` with no version number in it reads "unknown (…)", saying why.
- `bin/council` (the isolation design's S3): a run's id is a uuid, never the run dir's basename; `examine` judges
  every source the run recorded again (a brief's repo that became confidential refuses it); the Codex arm hands
  harness `--deadline`, so harness's start waits come out of the arm's bound; the dot rule in `fence_root` is gone
  (the seatbelt quotes paths); the unattended rule and the marker are the core's `common`. Its header names the
  fences F1–F7 in order. Its live table, `settings/models.json`, is on `autofinish_exclude` and `autofinish_leaks`.
- `bin/council`'s copies are written by git (the isolation design's S2): one pack of the commit's trees from
  the home, indexed in the arm's box, a commit made by `commit-tree` and checked out with `core.protectHFS` and
  `core.protectNTFS`, so a `.GIT` folder or a `GIT~1` name fails the arm, named. No attribute of the tree
  applies (an export-ignore path is there, an `eol=crlf` file byte for byte), and the copy is the arm's to write.
  The review's repo is the same with two commits, the merge base and HEAD's tree (never a clone);
  `make_copy`, `tree_matches` and the review's chmod walk are gone. The copy's own `.codex/`, `.agents/`,
  `.gemini/` and `.claude/settings*.json` are stripped (skip-worktree in the review's repo, so its diff is
  untouched) and named in the Receipt. `examine` writes the papers and the draft into each arm's box and names
  them in its prompt, never inlining them.
- `bin/council`'s Codex arm keeps its shell (the owner keeps the account's connectors, 2026-10-30): the
  `codex plugin list` gate, the text-only road and its inline files are gone, and F7 holds instead — every arm's
  login off the disk from its first vendor request (Claude's on a pipe), read at its first tool call, its strings
  looked for in everything the arm leaves; an arm failing F7 is failed and its paper withheld. The Receipt says
  where each login was. The Codex arm's proxy record now has the shape the Receipt reads (a real run would have
  crashed `council receipt`).
- `bin/council`'s arms keep their tools, fenced by where they run (the isolation design's S1): each arm in a
  box of its own under the core's `fence.py` — the seatbelt, a proxy, a scratch home, an allowlisted
  environment — with the Claude arm's Bash, Write, Edit and web tools on (no `--restricted`; Bash only while
  `claude mcp list` names no connector but Anthropic's docs), the Gemini arm reading its copy with its tools on
  under our PreToolUse hook, and the Codex arm text-only while the ChatGPT login has a plugin of the owner's
  installed (`codex plugin list`: Gmail, Google Drive, Google Calendar, Google Contacts today; the review is
  refused meanwhile, needing the shell). The record from each CLI's own log replaces the command witness;
  the Receipt prints what each arm did and the hosts its proxy saw. `--research` opens each proxy to the web.
  A commit holding an env file or a vault folder refuses every arm; a paper holding a credential's shape is
  withheld from examine. Off macOS every arm is refused (no seatbelt).
- `bin/council run|examine|review|receipt` (principal tier S3, docs/principal-tier-2026-10-26.md): blind
  position papers from an Opus arm (`claude -p --restricted`, Read, Glob and Grep), a Codex arm
  (wharf-runs' `harness` research mode) and a Gemini arm (`agy` headless, Gemini 3.8 Flash High, the
  brief and named files inline, "Do not use any tools" first), each on its own read-only copy of the
  commit's tree (from git's objects: no `.gitattributes` export rule applies) outside ~; a blind, shuffled cross-examination; the build path's `codex exec review` on a
  two-commit scratch repo; and the Receipt (requested and observed, login, cost, completion state). A
  confidential scope's repo or an unreadable registry is refused before any copy; a guarded home, brief
  or draft needs each vendor's quote (the gate's `vet`, per source); the Claude arm's login is judged by
  lighthouse's `account allowed` first; an arm without its fence is refused (the Gemini arm's includes
  agy's PreToolUse hook answering ask or deny when run); a Codex command naming a path outside the copy,
  a Codex item the witness does not read (an MCP call, a web search) and agy's empty SUCCESS each fail
  their arm. The rows `council.opus`,
  `council.codex`, `council.antigravity` and `council.antigravity-claude` (off) ship in this module's own
  `settings/models.json`; the config dir's `wharf/models.json` wins over it.
  The landing review's fences (2026-10-28): `--approved` refused from an unattended caller; the run dir
  0700 and marked `.council-run`, each whole-repo copy removed when its verb ends, the Gemini arm given no
  copy (its named files read from the commit, capped in UTF-8 bytes) and its prompt on agy's stdin as one
  stream-json message, never argv; a tool step agy did not deny fails its arm; agy's settings holding an
  unknown key or not reading refuse it, and the stand-ins' settings paths count only beside a stand-in
  agy; the Codex witness also flags a bare `/`, `$TMPDIR`, `$OLDPWD`, a cut `${PWD…}`, `cd -` and
  pushd; the Receipt's login read back (`account which`, the config dir's `.claude.json`, `codex login
  status`; "unknown" for agy), its observed model from claude's modelUsage and agy's init event, "not
  reported by <cli>" for the rest, and `codex exec review`'s all-zero usage said so; a review's scratch
  repo failing records a failed arm, and `receipt` of a dir with no run.json is refused.
- `pr`'s sweep-gate re-judge takes a `handed` run (task-shape S2): judged by wharf-runs' `handed_held`, as its
  start was, so its own edit into a gated path readies (D1-C), and by the mode now: ask, or a mode that will not read,
  holds it, unless its start held it already, on the mode or by `handed_held` (then readied with the `hold` label); with rule M it is re-judged as a
  mode launch. Its stop names the hand-over, not the sweep. The brief and handed roads read no `--name-only` diff
  they never use.
- `ci-provider --pick` (ci-two-orgs, 2026-11-01): the Linux share runs on the CircleCI lane with the most month left
  above its reserve, moved by the repository variable `CI_CIRCLECI_PROJECT` to the project the lane's `projects` names
  for the repo; off when no lane has any, or when it may stand on a lane that is out and cannot be moved or told. An unread lane is never chosen, a move waits an hour unless the lane it
  leaves is out, and the project is written before the share comes on. With no lane naming a project the first is
  judged as before, unless the variable holds a project no lane names, which turns the share off.
- `ci-provider --runner caps` (2026-10-31): each runner's custom labels set to its capabilities in
  `wharf/ci-runner-caps.json`, one PUT per runner, additions before removals, each write's rollback printed
  even when its read-back differs; refused before any write when a runs-on, a variable's or a literal one,
  would be left with no runner, or when `--name` names no runner.
- `--runner install` registers a runner listed in that table with its capabilities, plus any own label of the
  labels key a runs-on or a variable in any workflow still asks for or a file no reader judges names, said; the
  variable it routes never takes that label. A label the runner would not carry is warned of. An already
  configured runner's labels are set by `caps` before the wait for it online.
- `--to self-hosted`'s literal form names what the repo needs, not a machine (2026-10-31): `[self-hosted, macOS,
  <capabilities>]` from ci.json's `needs`, which now takes capabilities beside the lanes' words (no OS named:
  macOS; another OS is refused, for the variable form) and crosses a switch; a literal naming the labels key's labels stays the tool's own,
  and a re-run replaces it, saying so. A `needs` label no runner in the table lists is warned of. The labels key
  keeps the runner's name. The pick meets a capability only on a self-hosted lane naming it, and reads a
  literal on the lane whose list holds it.
- `--runner caps` judges runs-on it did not (2026-10-31): `[macOS, x]`, the label alone, a block list, a quoted
  key and a variable holding one label, in the checkout and on origin's default branch, fetched, which GitHub runs
  until a branch lands, and unread is a refusal; anything but plain labels is unreadable, which refuses a change
  taking a label its text names off every runner, and is said otherwise. Status reads such a literal before the
  labels key, and claims nothing of one it cannot read. The host-write scan reads a literal naming `macOS`.
- The self-hosted kind is `self-hosted` everywhere (2026-10-31): `wharf/ci-runner-kind` now lists older names,
  which ci.json and `--to` read as the kind and `--to` writes back as `self-hosted`. An overlay's key needs no
  change.
- `test_ci_provider.sh` reads YAML with PyYAML rather than ruby, which a Linux node may lack.
- checkpoint's vendor guard denies the kick roads dispatch's deny list names (`dispatch --kick`, `dispatch-queue
  kick`, `dispatch-rc kick-listen`): queue S8 and the Codex guard landed side by side, and the suite's count of the
  list failed on main (the fix landed on main by itself, with no entry; this line records it).
- The finish skill removes a `pickup seed --from` `.review` with its brief on both roads (`git rm` and `git mv`):
  a `.review` left alone made every later dispatch of the branch refused for good (S6's sixth landing review).
- `ci-provider --pick` switches a repo's Linux share by the CircleCI lane's budget (ci-budgets, 2026-10-31): where
  check.yml reads `CI_LINUX_ELSEWHERE`, an over-budget or unread CircleCI account turns it off (the runner takes the
  whole line, and check-linux.yml posts check-linux green itself), and an account under budget turns it back on only
  while main requires check-linux, an hour after the last off; it goes off too when main stops requiring it.
  Same `--apply` guards and log as the runs-on flip; a refused share write exits 3 and leaves the runs-on half running. `gh` missing from PATH is an
  unread answer, not a traceback.
- The Codex and Antigravity guard (`hooks/checkpoint.py`, `vendor_denied`) denies `dispatch-queue kicked`, the kick's
  receiver, which is on no list of dispatch's but which Claude's substring rule `*dispatch-queue kick*` denies (queue-rank,
  2026-10-31).
- `ci-circleci rerun JOB` reruns a job's workflow from failed: once, only a workflow that ended failed or error
  and neither has a rerun nor is one; its pipeline ran on the checkout's branch (or `--branch`'s; job numbers are per project); it returns once the rerun is listed (up to `$CIRCLECI_LISTED_WAIT` s, 0 to 600, read before any request), and a POST that failed says the rerun may have started. `wait` judges the newest workflow of each name, so a green rerun beside its failed
  original exits 0.
- The finish and evacuate skills state their lines with their marks (✅, ⏳, 🛑); checkpoint's declared-line
  refusal suggests the marked WAITING FOR SOMETHING line.
- `session_status` reads WAITING FOR NOTHING (the core's `idle` kind) as done.
- checkpoint judges another CLI's call (vendor-hooks, 2026-10-29): a payload from lighthouse's
  `vendor_hook.py` carries `regatta_cli`, and meets every gate — D1's deletions, the push and tracking denies, a
  write on a primary's main — but takes and honours no worktree lock and records no carry (VENDOR: no vendor
  session reports the end that frees a lock). An unattended one (either marker name, the core's helper) is refused
  every verb on dispatch's launch-time deny list (`vendor_denied`: `git push`, `gh`, `ssh`, `scripts/deploy.py`,
  `pr merge|ready`, the queue's verbs, `requeue` among them since the finish review of 2026-10-31), each judged on a simple command's words; test_checkpoint.sh reads the list
  from dispatch and fails on an entry it does not deny. A vendor call remembers no claim either.

- checkpoint denies every session, attended or not, a hand write of the force mark
  (`force/` in run-seed's cache folder, dispatch-queue S4): it stands for the owner asking for "force" (any wording since 2026-10-30);
  only wharf-runs' `force_mark` hook writes it and only dispatch spends it. Reading it stays allowed.

- `finish-stuck-rebase` says it needs git 2.40 or newer at its start (exit 1, nothing changed), and its
  suite fails once naming the floor on an older git: macOS 12's Apple git 2.37 failed it with
  `fatal: ref HEAD is not a symbolic ref` on a 2016 runner Mac (2026-10-28).
- `branches.seed_task` judges a seed made off another branch's tip (`Seeded-From:`) from that tip, and
  `seed` is a whole carry kind; `pr carried` reads the repo's `carried` pointer beside the worktree's
  (routed comments S3).
- `/finish` step 5 removes a seed's `.review` with its brief (confidential-reach S5).
- `ci-provider --runner install`: a runner whose frozen LANG is no locale on its Mac (C.UTF-8 from a
  newer Mac's ssh, on macOS 12) takes an installed UTF-8 one and restarts, so its jobs no longer run
  in C (ci-fleet follow-ups, 2026-10-27).
- `ci-provider` status says where an automerge.yml reading `<var>_AUTOMERGE` runs, and the runner-Mac scan reads that form.
- `ci-provider --runner` serves a fleet of runner Macs: the osx-x64 build beside osx-arm64 by the Mac's
  `uname -m`, `--host`/`--name`/`--labels` for a further Mac, `--instance N` for a further runner on one
  Mac, and an install that never narrows or re-routes a variable other registered runners serve. The
  split runs-on form (`NAME_FULL` for a push, the nightly run and a hand start) is read and kept as the
  variable form, and status reads both (ci-fleet, 2026-10-27).
- `bin/ci-circleci`: a repo's CircleCI runs through the API (trigger with parameters, wait, step output,
  artifacts), the token read from the main checkout's `.env` and sent to CircleCI's hosts only (circle-linux,
  2026-10-26).
- checkpoint's 🐑 failure hint names `keel sheep <doc>`, not `memo sheep` (peer-manager-relay, 2026-10-26).
- `branches.seed_task` takes a routed seed for a seed (`seed_paths_ok`): a doc the commit's `Routed-By:`
  trailer names, changed by its `Routed:` line alone, besides the brief, so the reaper and the archive's
  dropped-seed road see it (routed comments S2's landing review, 2026-10-26).
- `ci-provider REPO --pick [--apply] [--usage FILE]` (lighthouse-ops S1, the owner's D2-A): the lane a repo's
  check takes, from lighthouse's `ci-lanes.json` and `ci-budgets.json`, its ci.json `needs` (absent: macOS),
  the trust refusals on every self-hosted lane and an online runner, the sampler's queue; hosted minutes only
  on the desk's fresh usage, else over budget. `--apply` writes the runs-on variable on `lighthouse/ops-host`
  only, only in the variable form and only on a change, logging the old value and its undo to `ci-pick.jsonl`.
  A hosted lane's `runs_on` is a hosted image's name (`ubuntu-*`, `macos-*`, `windows-*`); a repo whose
  current lane it no longer fits, whose runners are unread or whose check sat queued exits 3 when no other
  lane takes it.

- checkpoint never pushes a branch that already landed: before a push, `publish()` asks GitHub
  (`common.landed_pr`) whether a pull request from the head merged while none is open, and if so
  keeps the commits local, opens no WIP PR, and tells the session its worktree is spent, with the
  fresh-branch recipe by absolute path, on screen at Stop and to the model at the next prompt. The yes
  is kept per branch in the state dir's `spent.json` with the origin ref beside it (one lookup per
  spent worktree; asked again once that ref moves); a PR whose merge commit HEAD holds (a reused name),
  one into another base, or one from another head is no yes; every GitHub failure pushes as before.
  sync's `push_left` leaves no retry marker for such a branch. A session in #169's old worktree had pushed it back and opened the stale #171
  (night-landings finding 3, 2026-10-25).

- The template's `check.yml` and `automerge.yml` key their concurrency group on draft (`…-draft` / `…-live`), so a
  `synchronize` run that still says draft, and skips, can no longer cancel the `ready_for_review` run
  started a second before it (the 2026-10-25 race; regatta's own the same). A repo made
  from the template before this copies the line by hand.

- The template's `check.yml` names its job `check (draft)` on a draft, so the skipped draft run no longer reports
  under the required `check`; its `automerge.yml` reads the last 20 `check.yml` runs on the head, filtered to those
  not skipped, instead of the newest alone, and reads `hold` live before arming (ci-draft-race step 2, 2026-10-27). Read back live on a draft head: a
  skipped job reports the name expression's text, never `check`.
- `review-gate plan --principal` (principal tier S5): a principal build gets the top tier (reviewer xhigh, CR
  xhigh) at any size, and a tight or lowest week holds it rather than lowering it, saying to review from a login
  with room or wait; a branch whose own brief names a principal tier is found without the flag (through
  wharf-runs' blueprintlib, a peer). `/finish`'s review step says so. A brief that says principal unclearly is
  read as principal, and one `/finish` step 5 removed is read as it stood before.

- Two principal heads (principal tier S2, docs/principal-tier-2026-10-26.md): `principal-architect`, Fable at
  `xhigh`, a fourth head on the architects' body with no probe cap and a mandatory Receipt; `principal-worker`, Opus
  at `xhigh`, on `sr-worker`'s body, which gains a shared marker, with a pre-mortem and a Receipt in its hand-back.
  `test_agents.sh` holds both shared bodies and each head's model, effort and Receipt line.

- `/finish` step 11.4: a landing another Mac sent here (`--unattended … --from=<host>`, which
  `autofinish-run`'s job writes) takes that host's path, so a laptop sweep's landing merges on the other
  Mac as it would have on the laptop (D2-A of the lander's move, 2026-10-23).

- checkpoint's 🐑 note carries a `keel sheep --hook` row's `note` (keel's publish-budget warning), after
  the pages and any failure (spacesheep-tiers, 2026-10-24).

- sync.py runs `secrets check --fix` only under claude-host (orca-launcher S4, 2026-10-25): `.env` is a link
  into Drive's _secrets, which an ungranted responsible process (Orca's app) blocks on.
- `session_status` reads the core's `handed` closing kind as its own status, `handed to its launch`
  (2026-10-25, yolo-launch review D1-B), so helm can tell a hand-over from a run waiting on its own work.

- `tend` reads a refused push of a stale branch (non-fast-forward, fetch first) as a `WARN` line and
  counts the repo tended; any other failed step is still `FAILED` (embark 2026-10-24 D13). Its new
  suite, `tests/test_tend.sh`, joins the check.

- checkpoint denies writes in a primary checkout on a detached HEAD (hookwatch's pin) as on main, and
  guards /autofinish's marker and the yes at the brief as records under an unattended run; sync.py names a
  detached primary, and hookwatch's pin when its state names it (autofinish-exclude landing review, 2026-10-24).

- `pr ready` and `pr merge` judge a `by=brief` run by autofinish's `brief_held` (autofinish-exclude S7,
  2026-10-23): the yes at the brief lands class 1 and 3, never class 2, `in_place` or the list.
- `review-gate plan`'s path rule (autofinish-exclude S5, 2026-10-23): a branch that changes a path under
  the base's `autofinish_exclude` or `review_xhigh` gets reviewer xhigh + `/code-review` xhigh at any size
  (a tight week still lowers the second to high); `plan` prints the path, `--json` carries it as `gated`.
- The second landing review of skipper-modes-followups-2 (2026-10-24), main's denials restored: the shed
  guard's command start counts `if`/`elif`/`while`/`until`, `time` and `eval` again; the record guard reads
  a redirect inside awk's quoted program and sed's `w` again, catches sed's combined `-Ei`/`-ni` and gawk's
  `inplace.awk`, follows a `cd` as typed (a two-step `cd`, a relative path from the parent folder, a
  subshell's `cd` ending at its `)`, a loop's own line), judges a redirect by where its target lands, and
  skips heredoc bodies. `pr ready` labels a held launch `hold` itself, `--hold` or not (`held_launch()`).
- The follow-ups' landing review, its smaller findings (2026-10-23): the shed guard reads `unset`, the
  setters and an un-export only at a command's start (`rg export DISPATCH_LABEL=` is a search); the record
  guard catches `awk -i inplace`, reads a `cd` into a record folder as a read and what writes after it
  there as a write, and ignores a commit message quoting a redirect. `pr merge` refuses a held launch's
  own session (`hold` or `keel_hold` in autofinish.json), and the re-check judges by wharf-runs'
  `effective_mode`, naming the start's `land_mode` beside the mode now.
- `pr merge` waits for the base's required checks on the head before merging (2026-10-23). The
  protection refuses a non-admin token while `check` runs, and never an admin's: two PRs merged on
  the laptop before their run finished, which the scoped local check (wharf-runs' `check`) made a hole.
  `common.required_contexts` reads the protection, `check_state` the newest non-skipped run per
  context; a failure refuses at once, a run still going after the wait ends `NOT merged — … still
  running`, and /finish's step 11.4 leaves such a PR to automerge.

- `pr ready` and `pr merge` judge a `--by ship` run's gates and held slice again, as a sweep or mode
  run's (skipper-resilience S6's finish review, 2026-10-23): the keel's yes predates the run's own edits.
- The skipper-modes follow-ups (2026-10-23): the checkpoint hook's shed guard reads the shell's setters
  (`export`, `declare -x`, `typeset`, `local`, `readonly`) as assignments and an un-export (`export -n`,
  `declare +x`) as an unset, and an emptied value before `;` or `&`; under CLAUDE_UNATTENDED it denies a hand
  edit of helm's plans root (plan.json, branch-modes.json) or a dispatch run record — the Write/Edit tools,
  and a Bash command naming one that is no reader. `bin/pr`'s re-check of a mode launch reads the mode now,
  else autofinish.json's `eff_mode`, never a bare `by: yolo`.
- `repos --branches` (knowledge-layers S4, 2026-10-22): a confidential scope's repo is one counted
  line — no name, branch, PR or path — and is never classified or reaped from there; `--scope
  <scope>` lists that scope's repos alone.
- `scopes set SCOPE --yard HOST|none` (skipper-resilience S2, 2026-10-22): the scope's yard, a host
  `lighthouse/hosts` lists, or `null`; `--confidential | --open` is optional now, and `--yard` alone
  keeps the flag and the login. `scopes check` names a yard that is neither a host string nor `null` (`regatta check`
  names one `lighthouse/hosts` does not list), and a confidential
  scope's yard that its anchor is not on (the anchor's `hosts` in the registry).
- The skipper-modes landing review (2026-10-22): `bin/pr ready|merge` holds a `dnd` launch to the
  gates as a sweep's, and judges every mode launch again by autofinish's held slice under the mode
  now (a mode lowered mid-run, or the run's own edit into the slice, stops it); the checkpoint hook
  denies an unattended run a command that sheds CLAUDE_UNATTENDED (`env -u`, `unset`, an emptied
  value, `env -i`) or types `DISPATCH_LABEL=`; the architect pair's `Reversible:` paragraph says what
  `keel yolo` and `--dnd` take now.
- `sync.py` reads the account registry from the config dir's `lighthouse/accounts.json` ($ACCOUNTS_FILE
  over it), as `account` does, no longer from a path into the owner's vault (2026-10-22).
- The scrub (2026-10-22): no host, login, person or overlay path in the module's files. Two keys
  join `wharf/`: `ci-runner-kind`, the self-hosted kind's name in ci.json and `--to` (default
  `self-hosted`), and `hosts`, the Macs a new repo clones on (`github-repo`), all but the laptop
  cloning as the machine account (`repos --github`). The knowledge repos are atlas's
  `atlas/layer` and `atlas/vault`, read by the new `lib/knowledge.py` (checkpoint's
  knowledge-commit recipe, `sync.py`'s fast-forward, `finish-stuck-rebase`'s default). The owner's
  name is the core's `regatta/owner` where a message or status says it (`session_status`'s
  waiting words and ask-words, `branches.CONFIRMED`), else "the owner". `sync.py` reads the
  accounts file as the core does (`lighthouse/accounts.json`) and `secrets` through
  `common.tool()`. `fork_claude_session` opens the fork with `claude -r`. The core-missing line
  names no overlay path. An overlay-written workflow.json's note now names `wharf/repos.json`, so
  each is rewritten once at its next start; the pre-push templates' messages say "the owner",
  so `bin/repos --hooks` proposes each repo's refresh once.
- `/finish --unattended --yolo|--dnd [--hold]` (skipper-modes S3b): without `--hold` the ship's mode is
  the yes and step 11 merges on any host; with it, a ready PR held from automerge and `⚠ step 11 —
  held`.
- `/finish --yolo` reads `Taken unattended (the owner's dnd, …)` beside the yolo line (skipper-modes S2).
- `agents/sounder.md`, the link to sextant's sounder, is gone (the Sounding's S4): a config dir's
  `agents` is now a folder of one link per module agent file, so sextant's file is linked from its
  own module and wharf holds only its seven.
- The architects' shared body gains the Sounding's stance (3a: `firm:` or sounded, a `Verdict:` line)
  and Landscape (4a: what exists, before any build), and the skeleton both lines; carried from the
  overlay's sounding branch (2026-10-21). A third head shares the body: sextant's `sounder`, linked
  here as `agents/sounder.md`; `tests/test_agents.sh` checks all three.
- When checkpoint refuses a whole suite, it tells vendor builders the launcher runs the check after the build.
- `scopes` writes the confidential flag (knowledge-layers S1, 2026-10-21; the owner's D3: "make a
  scope configurator on regatta that lets me set which ones are confidential"): `scopes set SCOPE
  --confidential|--open [--login LABEL|--no-login]` edits the one scope's object in the registry's
  text, its hand layout kept and the edit proved by parsing back; `scopes configure` is the
  checklist, toggled by number at a terminal; `scopes paths SCOPE` prints the core's
  `scope_paths`. `check` now fails a flag that is no bool, a login that is no label, and a
  confidential scope whose anchor is on this Mac without `memory/`; it names the flagged scopes.
  Membership (globs) is the core's `scope_members`. `set` and `configure` replace the file in one
  step (a hook never reads it half-written), refuse a registry in a primary checkout on `main`
  (write a `claude/*` worktree's copy through `CLAUDE_REPOS_JSON`), and `set` refuses a flag it
  does not know, a flag as the login, and a call that asks no change (exit 2).
- `ci-provider` moved in from the overlay (2026-10-20; the owner: "ability to switch repos between providers like
  this is useful"), with `templates/ci/` and its suite. It finds the core through `lib/core_path.py`
  and its templates in the module; `repos` loads it as its sibling in `bin/`, never through
  `common.tool()` (missing or raising: `ci: ci-provider unloadable (…)`).
  The runner Mac's ssh alias, labels and user are config keys (`wharf/ci-runner-ssh`,
  `wharf/ci-runner-labels`, `wharf/ci-runner-user`; `config-keys` lists the first two): absent, `--to`
  the self-hosted kind and `--runner` refuse, nothing else changes. `--to <kind> --runs-on-var NAME` (by
  itself CI_RUNS_ON where `.helloworld/` is) writes runs-on through a repository variable, which
  `--runner install` sets and status reads, so a published check.yml names no machine. The composed
  config.yml's marker no longer names the overlay; one composed before still reads as generated.
  The templates' headers (`templates/code/.github/workflows/check.yml`, `templates/ci/`) name no
  host, login or overlay either, and every file rendered from them copies that; an existing repo's
  file differs only in comments, which no switch counts. Only the tool's two runs-on forms are its
  own (the labels key's labels literally, the variable form exactly): any other is a hand edit a
  switch holds, a variable it never writes, and the self-hosted kind only when it names one of the
  key's own labels (the review of 2026-10-21).
- Landing order for the move (2026-10-21): this branch first, then the overlay's
  `2026-10-21-ci-provider-shim` branch (its `ci-provider` becomes a source shim of this file), then
  `bootstrap.sh --config` on each Mac to write `wharf/ci-runner-ssh` and `wharf/ci-runner-labels`.
  Until the last, `regatta check` reports those two keys missing on a Mac with the overlay, and
  a switch to the self-hosted kind and `--runner` refuse there, naming the file.
- The wharf rename's S6 (2026-10-20), carried from the overlay: the launch word in the agents, `/evacuate`,
  `/new-project`, `/todo` and the CI templates' comments.
- Carried from the overlay (the wharf rename's S5, 2026-10-20): `session_status` writes `waiting on
  skipper` (`RELAYED_BEFORE_S5` keeps the old line) and finds helm's `helmlib.py`, else `planlib.py`;
  the launch word in `repos`, `github-repo` and `test_repos.sh`; `/todo` names `bin/helm`'s verbs and
  `DISPATCH_SHIP`. `install.sh --check` probes `planlib.py` when `helmlib.py` is absent, as
  `session_status` reads it.
- `ci-provider`'s pick and overflow tick write from the home of the registry's role `desk`, else `lighthouse/ops-host`.

## 0.2.0 — 2026-10-19

- The second half moved in (the design's B6): `repos`, `scopes`, `github-repo`, `tend`,
  `finish-stuck-rebase`, `fork_claude_session.py`, `session_status.py`; the skills `/new-project`
  and `/fork`; the seven agents (`architect`, `sr-architect`, `worker`, `sr-worker`, `reviewer`,
  `reviewer-high`, `code-reviewer`); their suites.
- The registry, repos.json, is read through the core's `common.repos_json()` alone (C3), never
  a file beside the tool; `github-repo` lands a new line in whichever repo the registry really
  sits in.
- New optional peers through `common.tool()`: `trust-projects` and `rc-hosts` in `repos --clone`
  (G8, G2), `knowledge-commit` in `github-repo` (G6). `session_status` takes the guarded list
  from the registry's `guarded` key (G32), and from helm's planlib only while that key is absent.

## 0.1.0 — 2026-10-19

- First cut, moved in from the overlay (the design's B5): the hooks `checkpoint`, `sync`,
  `branches`, `carried`, `worktree_allow`; `pr` (in `libexec/`, reached as `regatta pr`);
  `review-gate`; the skills `/finish`, `/evacuate`, `/todo`; `templates/code/`; their suites.
- The core is found by `lib/core_path.py`; each optional peer through `common.tool()`: keel,
  autofinish, pickup, usage-report, tier_check, claude-settings, sheep. Absent, each is skipped
  with what is lost named (`install.sh --check`).
- `review-gate` logs to the core's log dir when usage-report is not installed.
