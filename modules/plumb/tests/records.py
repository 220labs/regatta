"""Asks' real interruptions/corpus road sees overrules outside docs/."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
own_config.own(T, "asks.sh")
if not common.tool("keel"):
    print("skip: records overrules fixture needs keel")
    sys.exit(0)

scratch = T / "records-overrules"
repo = scratch / "projects" / "records-demo"
repo.mkdir(parents=True)
template = scratch / "template"
template.mkdir()
cfg = scratch / "gitconfig"
cfg.write_text("[user]\n name = Tester\n email = test@example.invalid\n[init]\n defaultBranch = main\n")
env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
env.update(GIT_CONFIG_GLOBAL=str(cfg), GIT_CONFIG_NOSYSTEM="1", GIT_TEMPLATE_DIR=str(template),
           INTERRUPTIONS_PROJECTS=str(repo.parent), INTERRUPTIONS_LOGINS=str(scratch / "no-login"),
           ASKS_STATE=str(scratch / "state"), CORPUS_ROOT=str(repo.parent))
now = dt.datetime.now(dt.timezone.utc)
env.update(GIT_AUTHOR_DATE=now.isoformat(), GIT_COMMITTER_DATE=now.isoformat())


def git(*args):
    subprocess.run(["git", "-C", str(repo), *args], env=env, check=True, capture_output=True)


git("init", "-q")
workflow = repo / ".claude/workflow.json"
workflow.parent.mkdir()
workflow.write_text(json.dumps({"records": ["docs/", "ventures/"]}))
for rel in ("docs/first.md", "ventures/x/second.md"):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# A route\n\n- **D1 — Which route?**\n  - A — First\n  - B — Second\n\n"
                 "  ➤ Recommended: A\n\n  ➤ Answer:\n")
git("add", ".")
git("commit", "-qm", "ask")
for p in (repo / "docs/first.md", repo / "ventures/x/second.md"):
    p.write_text(p.read_text().replace("➤ Answer:", "➤ Answer: B"))
git("add", ".")
git("commit", "-qm", "answer")
digest = scratch / "digest.json"
digest.write_text(json.dumps({"sessions": []}))
result = subprocess.run([sys.executable, str(B / "asks"), "run", "--digest", str(digest), "--no-model"],
                        env=env, capture_output=True, text=True, timeout=60, check=True)
rows = [json.loads(line) for line in (scratch / "state/overrules.jsonl").read_text().splitlines()]
assert len(rows) == 2, (result.stdout, result.stderr, rows)
assert {r["session"] for r in rows} == {"records-demo/docs/first.md", "records-demo/ventures/x/second.md"}, rows
assert {r["channel"] for r in rows} == {"memo"}, rows
assert {r["kind"] for r in rows} == {"overruled"}, rows
assert {r["date"] for r in rows} == {now.astimezone().date().isoformat()}, rows  # interruptions dates a row locally
print("records: asks logs both committed memo overrules through interruptions, with proven dates")
