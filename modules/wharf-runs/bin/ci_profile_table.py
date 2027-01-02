"""Reviewed production profiles, separate from the executable CI reader (S52).

Only the installed reader imports this table. It is never read from the compared repository.
Historical shard reviews count ci_profile.py as an input; this table alone is outside its own digest.
"""
from typing import Mapping


def production(ProfileTable, WorkflowAudit, SetupAudit, ShardAudit, BlobPin,
               PR_WORKFLOW, MAIN_WORKFLOW, CHECKOUT_ACTION, CHECKOUT_ACTION_SHA, EVENT_VARIABLES):
    # --- Audited production table (real check-linux.yml + check.yml + setup chain, audited 2026-12-26) --------------------
    _SELF_HOSTED_ROOTS = dict({"HOME": "runner-temp-home", "TMPDIR": "runner-temp-tmp",
                                  "GIT_CONFIG_GLOBAL": "runner-temp-gitconfig", "PATH": "linux-path-file"})

    # The modules whose own suites neither shard runs: a module this does not name has its tests read. A digest depends on what is
    # left out, so a review keeps its list: a renewal that changes one adds `_UNREAD_2` beside it.
    _OTHER_SUITES_1 = tuple("modules/%s/tests/" % m for m in (
        "atlas", "aurora", "comms", "discord-rig", "gmail-rig", "helloworld", "helm", "imessage-rig", "keel", "lighthouse", "outlook-rig",
        "plumb", "sextant", "shakedown", "tailscale-rig", "telegram-rig", "wharf", "whatsapp-rig"))
    _UNREAD_1 = {
        "modules/*/CHANGELOG.md": "prose no member names or opens",
        "modules/wharf-runs/bin/ci_profile_table.py": "trusted reader table; historical shards do not load it; its name and mode still count",
        **dict.fromkeys(_OTHER_SUITES_1, "another module's suite: no member names one, and share.sh's own calls are pinned with the setup"),
    }


    def _wharf_runs_shard(shard: str, members: tuple[str, ...], inputs: tuple[str, ...], unread: Mapping[str, str], sha256: str) -> ShardAudit:
        """One of wharf-runs' two reviewed shards. The reasons hold for both."""
        return ShardAudit(
            id="wharf-runs-" + shard, group="linux-setup-v1", command="bash modules/wharf-runs/tests/check.sh --shard " + shard,
            members=members, inputs=inputs, unread=unread, sha256=sha256,
            reasons={
                "ID: unset -> 'wharf-runs-%s'" % shard: "check.yml's own step reads it to name the shard; no tool does, and test_hail sets its own before it reads one",
                "LINUX_TOOLS: '1' -> unset": "only wharf's quality, its library and suite and the core's check.sh read it; no member runs one",
                "checkout-depth: 0 -> 1": "git is asked the checkout only for its folders' names; every history a case reads is a scratch repository's",
                "persist-credentials: False -> True": "they are a header for the forge's https address; no member reaches the checkout's origin",
                "seed-or-branch: True -> False": "no case's answer comes from the checkout's HEAD or refs; a `git ls-remote <scratch>` run there only opens them",
                EVENT_VARIABLES: "the members' tools read only token names, which neither workflow exports; wharf's quality, atlas's layer-check and shakedown's fence read others, and no member runs one",
            })


    return ProfileTable(
        workflows=(
            WorkflowAudit(
                id="pr-check-linux-v1", side="pr", event="pull_request",
                workflow=BlobPin(PR_WORKFLOW, "100644", "73e936c1a0b62f0e3de3a62f4d671c2b23fc338eff4b51303a7caf5d301d69a7"),
                job_prefix="suite (", checkout_action=CHECKOUT_ACTION, checkout_action_sha=CHECKOUT_ACTION_SHA,
                allow_seed=True, checkout_depth=0, persist_credentials=False,
                checkout_step="Run actions/checkout@v4", seed_step="seed the checkout",
                tools_step="the twin's runner's tools", suite_step_fmt="the suite",
                container="", working_directory="", shell_bookkeeping=("rc=0;", "d=.github/ci"),
                exports={"LINUX_TOOLS": "1"}, self_hosted_roots=_SELF_HOSTED_ROOTS, setup_group="linux-setup-v1",
            ),
            WorkflowAudit(
                id="nightly-check-v1", side="main", event="schedule",
                workflow=BlobPin(MAIN_WORKFLOW, "100644", "a4b0b0df635bdf3b3229d7b7ba3a9613d24857bbe2094269847821d4407f00a6"),
                job_prefix="nightly-linux (", checkout_action=CHECKOUT_ACTION, checkout_action_sha=CHECKOUT_ACTION_SHA,
                allow_seed=False, checkout_depth=1, persist_credentials=True,
                checkout_step="Run actions/checkout@v4", seed_step="",
                tools_step="the runner's tools", suite_step_fmt="nightly {id}",
                container="", working_directory="", shell_bookkeeping=("rc=0;", "jh"),
                exports={"ID": "{id}"}, self_hosted_roots=_SELF_HOSTED_ROOTS, setup_group="linux-setup-v1",
            ),
        ),
        setups=(
            SetupAudit(
                id="linux-setup-v1", group="linux-setup-v1",
                blobs=(
                    BlobPin(".circleci/parts/check-linux.yml", "100644", "ad7e54cac696f69bd63ed4d1c9dd9e994dc6279a1cc5f1449d37e401ac075259"),
                    BlobPin(".gitattributes", "100644", "614165952b2a3c5d475f6ebd1233f2130b6ad72ad2ed5fba705f076da9409c00"),
                    BlobPin(".github/ci/fetch-meter.sh", "100755", "3b0b7d72290a0877bb5120913ef354457a15d37095078eb31c1f981b5ec4537c"),
                    BlobPin(".github/ci/linux-ids", "100644", "b7e059fd51e24ee82d32f6646faa3602bdcdc71ae26e201291abafa980645009"),
                    BlobPin(".github/ci/linux-tools.sh", "100755", "41156058b0e7f06f4bf0babf3cbb07cdf1f54667992224a9f09655ce50120c12"),
                    BlobPin(".github/ci/share.sh", "100755", "a3374b23af00b6d79007aec57d25adaad20370c1682a59797bfcbe17014a65f4"),
                    BlobPin(".github/workflows/check.yml", "100644", "a4b0b0df635bdf3b3229d7b7ba3a9613d24857bbe2094269847821d4407f00a6"),
                    BlobPin("modules/helm/tests/check.sh", "100755", "ae75391ca731e0f07ecadf0cc2077e2a28894cee70bd2731c5a98882550c9941"),
                    BlobPin("modules/keel/tests/check.sh", "100755", "1620d520f7ca3b383a6ea786183142be2132b56268ddce3ce37be45100bad976"),
                    BlobPin("modules/wharf-runs/tests/check.sh", "100755", "3a767982708c6b0699fe44b4420a0bdb207e9b7c06fc77dd02fc8f53531bb293"),
                    BlobPin("modules/wharf-runs/tests/suites", "100644", "8d188898d6010a4c6dc8f6dceb73f2abf8ca396bb7222f714745a3b6c02a8589"),
                    BlobPin("modules/wharf/bin/quality", "100755", "f38c2084be2d1de1388a5a3879e1658372287c18dcd760403090365d4c97600c"),
                    BlobPin("modules/wharf/lib/qualitylib.py", "100644", "614d44747439f6a6e4a525722c4a4f28eea624a6b6e7a88250077d85766e9dda"),
                    BlobPin("modules/wharf/settings/tools.json", "100644", "f12712a01fa9af0caa3dd40acfacbe0db6de70f9a1a29c959d518dbe5cde518c"),
                    BlobPin("modules/wharf/tests/check.sh", "100755", "35c70ddf8154065c7247056f6c469be872158fdf03263b4f449af68faea38e0e"),
                ),
                tool_pins={"claude_cli": "2.1.302", "node_major": "22", "ruff": "0.17.3",
                           "shellcheck": "0.11.0", "websockets": "15.0.1"},
                share_verb="share.sh linux", fetch_meter=True,
            ),
        ),
        shards=(
            _wharf_runs_shard("jobs", ("node", "test_hail", "test_clock", "test_berth", "test_canary_probe"),
                              ("modules/", ".claude-plugin/", ".helloworld/remote", "docs/builder-provisioning-2026-11-06/profiles/"),
                              {**_UNREAD_1,
                               "modules/wharf-runs/bin/main_red.py": "test_clock copies it with bin/; its loaders are autofinish-run's landing roads, "
                                                                     "helm's board and health, and no member takes one"},
                              "584e87a0bc053e23a25482743312bdb0c6583d67ac0b06939cddc8b0b9a8a28e"),
            _wharf_runs_shard("landing", ("test_autofinish_run",), ("modules/", ".claude-plugin/"), _UNREAD_1,
                              "c78192bcdc1b8f27190c021dd7ad7ff9ac2441c8f81e4a0c15afb79db8775619"),
        ),
    )
