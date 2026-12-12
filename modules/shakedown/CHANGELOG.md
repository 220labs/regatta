# Changelog

## Unreleased

- First release (test-env S2): `shakedown` module with `provision`, `run`, `report`, `drop`, and `list`; scenario runner with three verdicts (`green`, `red`, `blocked`), per-minute host memory sampling (2 GiB floor), wall and cost limits, unattended caller refusal, three smoke scenarios (`provision`, `install`, `queue`), and an offline stand-in suite; exit 4 for shakedown's own failure, never 1.
- A run stopped by Ctrl-C or SIGTERM drops the guest it launched and still writes its report; a scenario's `TIMEOUT_MIN` is wall-clock minutes whatever the poll interval; a guest of the node's name left by an earlier `--keep` run makes `provision` blocked, never red.
- A launch reads the hypervisor's list first, so a cut launch never drops a kept guest; the queue smoke cancels its probe on an interrupt; a SIGTERM after the scenarios waits for the drop; shakedown's own error mid-run still drops, reports and exits 4; a memory stop that failed twice drops the guest under an interrupt too; the Minutes column counts `drive`; output that is not UTF-8 reads with replacement characters.
- A memory trip stops only the run's own guest, never one an earlier `--keep` run left; a live run's SIGTERM while its report is written waits for the report; an `expect` that cannot read the controller's own tree is blocked, and any exception in `expect` other than a failed read of the node or the tree under test is shakedown's own (exit 4), never a red.
