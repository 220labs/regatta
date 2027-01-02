"""The board's real keel discovery includes workflow record directories."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest import mock

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board.sh")
sys.path.insert(0, str(B))
import helm_render as h  # noqa: E402

if not h.helmlib.peer("keel"):
    print("skip: records board fixture needs keel")
    sys.exit(0)

repo = Path.home() / "projects" / "records-demo"
(repo / ".claude").mkdir(parents=True)
(repo / "docs").mkdir()
(repo / "ventures/x").mkdir(parents=True)
subprocess.run(["git", "init", "-q", str(repo)], check=True)
workflow = repo / ".claude/workflow.json"
workflow.write_text(json.dumps({"records": ["docs/", "ventures/"]}))
for rel, title in (("docs/first.md", "First route"), ("ventures/x/second.md", "Second route")):
    (repo / rel).write_text("# %s\n\n- **D1 — Which route?**\n  - A — First\n  - B — Second\n\n"
                            "  ➤ Recommended: A\n\n  ➤ Answer:\n" % title)

# Only page-link lookup is replaced: memo_cards runs the installed keel's list command unchanged.
with mock.patch.dict(h.os.environ, {"PLAN_NO_MEMO": ""}), mock.patch.object(h, "_memo_at", return_value=(None,) * 3):
    cards = [c for c in h.memo_cards(set()) if c.get("repo") == "records-demo"]
    assert {(c["title"], c["open"]) for c in cards} == {("First route", 1), ("Second route", 1)}, cards
    assert {str(Path(c["doc"]).relative_to(repo)) for c in cards} == {"docs/first.md", "ventures/x/second.md"}, cards
    assert len(cards) == 2, cards
    workflow.write_text("{}")
    cards = [c for c in h.memo_cards(set()) if c.get("repo") == "records-demo"]
    assert [c["title"] for c in cards] == ["First route"], cards
shutil.rmtree(repo)
print("records: the board cards both memos through keel; without the key it keeps the legacy memo")
