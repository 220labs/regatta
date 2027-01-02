"""crew-report's hours (launchers, reply reading, one clock, the overhead, the lines); run by crew-report-hours.sh."""
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

IDS, CASE = itertools.count(1), itertools.count(1)
TEMP, TOOL = sys.argv[1:3]
FAILED = []


def check(name, got, want):
    print("%s %s" % ("ok  " if got == want else "FAIL", name))
    if got != want:
        FAILED.append(name)
        print("     got  %r\n     want %r" % (got, want))


class Week:
    """One case's own person: transcripts of 2026-W10 (Monday 2026-03-02), the config and the registry."""

    def __init__(self, registry=None, **config):
        self.root = Path(TEMP) / ("case%d" % next(CASE))
        self.person, self.rows = self.root / "person", {}
        self.live = self.person / ".claude" / "projects" / "-x"
        self.live.mkdir(parents=True)
        (self.root / "config").mkdir()
        self.config(**config)
        self.registry = self.root / "repos.json"
        self.registry.write_text(registry if isinstance(registry, str) else json.dumps(registry or {}))

    def config(self, **config):
        (self.root / "crew.json").write_text(json.dumps(dict({"cache": "", "transcripts": ""}, **config)))

    def add(self, kind, sid, clock, repo, content, message=None, **extra):
        cwd = self.person / "projects" / repo
        (cwd / ".git").mkdir(parents=True, exist_ok=True)
        n = next(IDS)
        clock = clock if "." in clock or "T" in clock else (clock if clock.count(":") == 2 else clock + ":00") + ".000"
        row = {"type": kind, "sessionId": sid, "uuid": "u%d" % n, "timestamp": clock if "T" in clock else "2026-03-02T%sZ" % clock, "cwd": str(cwd),
               "entrypoint": "cli", "message": dict({"role": kind, "content": content}, **(message or {}))}
        if kind == "user":
            row["origin"] = {"kind": "human"}
        self.rows.setdefault(sid, []).append(dict(row, **extra))

    def typed(self, sid, clock, repo, text="look at the roof now", **extra):
        self.add("user", sid, clock, repo, text, **extra)

    def app(self, sid, clock, repo, name):
        """A command the app ran itself: Claude Code gives it no origin."""
        self.add("user", sid, clock, repo, "<command-name>%s</command-name>\n<command-args></command-args>" % name, origin=None)

    def reply(self, sid, clock, repo, words, message=None, **extra):
        said = [{"type": "text", "text": " ".join(["plank"] * words)}]
        self.add("assistant", sid, clock, repo, said, dict({"id": "m%d" % next(IDS)}, **(message or {})), **extra)

    def run(self, *args):
        for sid, rows in self.rows.items():
            (self.live / (sid + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))
        env = dict(os.environ, HOME=str(self.person), REGATTA_CONFIG=str(self.root / "config"),
                   CREW_REPORT_CONFIG=str(self.root / "crew.json"), CLAUDE_REPOS_JSON=str(self.registry),
                   ACCOUNTS_FILE=str(self.root / "no-accounts.json"))
        done = subprocess.run([sys.executable, TOOL, "week", "--week", "2026-W10", *args], env=env, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
        self.code, self.text = done.returncode, done.stdout + done.stderr
        return self

    def table(self, head):
        """{first cell: the other cells} of the table whose header row starts with HEAD."""
        out, inside = {}, False
        for line in self.text.splitlines():
            if line.startswith(head):
                inside = True
            elif inside and not line.startswith("|"):
                break
            elif inside and not line.startswith("| ---"):
                cells = [c.strip().strip("*") for c in line.strip("| ").split(" | ")]
                out[cells[0]] = cells[1:]
        return out

    def main(self, name):
        """(prompts, replies, total) of a row of the main table."""
        cells = self.table("| project | prompts |").get(name)
        return cells and (cells[0], cells[1], cells[4])

    def line(self, start):
        return next((x for x in self.text.splitlines() if x.startswith(start)), None)


def launchers():
    w = Week()
    for n in range(9):   # a skipper relaunched every 15 minutes: each prompt opens a session of its own
        w.typed("skip%d" % n, "%02d:%02d" % (8 + n // 4, n % 4 * 15), "harbor",
                "You are skipper · harbor/a1b2, the skipper of scope harbor/a1b2 on host-a")
    w.typed("probe", "11:00", "harbor", "Reply with the single word ok.")
    w.typed("mine", "13:00", "mast", "Reply with the single word yes")
    w.typed("mine", "13:05", "mast")
    w.typed("mine", "13:15", "mast")
    w.typed("merge", "11:10", "harbor", "merge-roof\n\nDispatch's start merge could not merge origin/main into claude/x: "
                                        "1 conflict. You are its merge run: unattended, no one answers")
    w.typed("merge", "11:12", "harbor", "carry on")
    w.run()
    check("a skipper relaunched every 15 minutes, a probe and a merge run make no owner time",
          (w.main("harbor"), "machine starts 13," in w.text), (None, True))
    check("  a session the owner opens with a probe keeps the rest", w.main("mast"), ("2 · 10 min", "—", "10 min"))
    w.typed("skip0", "12:00", "harbor", "leave the roof for later")
    w.typed("skip0", "12:05", "harbor", "and paint the door")
    check("  what the owner types to a skipper counts", w.run().main("harbor"), ("2 · 5 min", "—", "5 min"))

    w = Week()
    w.typed("a", "10:00:00.100", "harbor")
    w.typed("b", "10:00:00.900", "mast")
    w.typed("a", "10:10:00.000", "harbor")
    w.typed("a", "10:15:00.000", "harbor")
    w.typed("b", "10:15:01.000", "mast")
    w.run()
    check("prompts under a second apart in two sessions are a launcher's; a second apart they are typed",
          (w.main("harbor"), w.main("mast"), "machine starts 2," in w.text),
          (("2 · 5 min", "—", "5 min"), ("1 · 0 min", "—", "0 min"), True))
    w = Week()
    w.typed("a", "10:00:00.100", "harbor")
    w.typed("a", "10:00:00.500", "harbor", "and the gutter")
    check("  two in one session are its owner's", w.run().main("harbor"), ("2 · 0 min", "—", "0 min"))
    w = Week()
    w.typed("a", "10:00", "harbor", "Reply with the single best option you see")
    check("  a person's own sentence that opens like the probe counts", w.run().main("harbor"), ("1 · 0 min", "—", "0 min"))


def replies():
    forty = " ".join(["paint"] * 40)

    def lone(words, at="09:00", text=forty, message=None, **extra):
        w = Week()
        w.reply("a", at, "harbor", words, message, **extra)
        w.typed("a", "12:00", "harbor", text)
        return w.run().main("harbor")
    check("a lone prompt adds its reply's reading: 600 words at 200 a minute and 40 typed at 40", lone(600), ("1 · 0 min", "4 min", "4 min"))
    check("  never longer than the reply had stood", lone(600, "11:58"), ("1 · 0 min", "2 min", "2 min"))
    check("  ten minutes at most, the typing in them", lone(5000), ("1 · 0 min", "10 min", "10 min"))
    check("  a paste is typed as 150 words", lone(200, text=" ".join(["paste"] * 900)), ("1 · 0 min", "5 min", "5 min"))
    check("  a command's arguments are typed words, the harness's blocks beside them are none",
          lone(600, text="<system-reminder>%s</system-reminder><command-name>/plan</command-name>\n<command-args>%s</command-args>"
               % (forty * 3, forty)), ("1 · 0 min", "4 min", "4 min"))
    check("  a subagent's text is no reply", lone(600, isSidechain=True), ("1 · 0 min", "—", "0 min"))
    check("  nor Claude Code's own stand-in", lone(600, message={"model": "<synthetic>"}), ("1 · 0 min", "—", "0 min"))

    w = Week()
    w.reply("a", "09:00", "harbor", 400, {"id": "one"})
    w.add("assistant", "a", "09:01", "harbor", [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}], {"id": "one"})
    w.reply("a", "09:02", "harbor", 400, {"id": "one"})
    w.reply("b", "09:00", "mast", 400)
    w.reply("b", "09:02", "mast", 400)
    for sid, repo in (("a", "harbor"), ("b", "mast")):
        w.typed(sid, "12:00" if sid == "a" else "13:00", repo, forty)
    w.run()
    check("a message written in two rows is one reply; an earlier message is not the one answered",
          (w.main("harbor")[1], w.main("mast")[1]), ("5 min", "3 min"))

    w = Week()
    w.typed("a", "10:00", "harbor")
    w.reply("a", "10:02", "harbor", 600)
    w.typed("a", "10:15", "harbor", forty)
    check("a reply read inside a run adds nothing", w.run().main("harbor"), ("2 · 15 min", "—", "15 min"))
    w = Week()
    w.reply("a", "09:00", "harbor", 600)
    w.typed("a", "10:00", "harbor", forty)
    w.typed("a", "12:00", "harbor", forty)
    check("a reply is read once: a later prompt after it adds its typing alone", w.run().main("harbor"), ("2 · 0 min", "5 min", "5 min"))
    check("  a hook's words beside the prompt are not typed",
          lone(100, text="yes<user-prompt-submit-hook>%s</user-prompt-submit-hook>" % ("word " * 200)), ("1 · 0 min", "1 min", "1 min"))
    w = Week()
    w.typed("a", "10:00:00.200", "harbor")
    w.app("b", "10:00:00.700", "mast", "/exit")
    w.run()
    check("a command the app ran in the same second makes no launcher of a prompt",
          (w.main("harbor")[0], "machine starts 0" in w.text), ("1 · 0 min", True))
    w = Week()
    w.reply("a", "09:00", "harbor", 600)
    w.typed("a", "10:00", "harbor", forty)
    w.typed("a", "12:00", "harbor", forty)
    w.app("a", "15:00", "harbor", "/exit")
    check("  a command the app ran answers none", w.run().main("harbor"), ("3 · 0 min", "5 min", "5 min"))
    w = Week()
    w.reply("a", "09:00", "harbor", 600)
    w.typed("a", "12:00", "harbor", forty)
    w.rows["b"] = [dict(w.rows["a"][0], sessionId="b", uuid="copied"),
                   {"type": "forked-from", "sessionId": "b", "from": {"sessionId": "a"}, "cutoff": "2026-03-02T09:30:00Z"}]
    w.typed("b", "15:00", "harbor", forty)
    check("  a fork's copy of the reply is the same one", w.run().main("harbor"), ("2 · 0 min", "5 min", "5 min"))
    w = Week()
    w.reply("a", "2026-03-08T23:30:00Z", "harbor", 1600)
    w.typed("a", "2026-03-09T00:02:00Z", "harbor", forty)
    check("a reply read before Sunday midnight and answered after it is in the week it was read",
          w.run().main("harbor"), ("0 · 0 min", "7 min", "7 min"))
    w = Week()
    w.reply("a", "09:00", "harbor", 600)
    w.typed("a", "12:00", "harbor", "Reply with the single word ok")
    check("a launcher's prompt read no reply", w.run().main("harbor"), None)

    w = Week(cache=str(Path(TEMP) / "kept"))
    w.reply("a", "09:00", "harbor", 600)
    w.typed("a", "12:00", "harbor", forty)
    cold = w.run().main("harbor")
    held = "".join(p.read_text() for p in (Path(TEMP) / "kept").glob("transcripts-*.json"))
    check("the cache holds word counts, never text, and answers the same",
          (w.run().main("harbor") == cold, bool(held), "plank" in held or "paint" in held), (True, True, False))


def clock():
    w = Week()
    for n, repo in enumerate(("harbor", "mast")):
        w.typed(repo, "10:00:0%d" % (n * 5), repo)
        w.typed(repo, "10:20:0%d" % (n * 5), repo)
    w.run()
    check("two projects worked side by side: the sum is twice the one clock", w.line("On one clock:"),
          "On one clock: 20 min. The total above, 40 min, counts parallel sessions once per project.")


def shared(**config):
    """30 min on harbor, 10 on mast, 60 on shed and 20 on dock, one after another, and the config given."""
    w = Week(**config)
    for sid, repo, times in (("a", "harbor", ("08:00", "08:15", "08:30")), ("b", "mast", ("09:00", "09:10")),
                             ("c", "shed", ("10:00", "10:20", "10:40", "11:00")), ("d", "dock", ("12:00", "12:20"))):
        for at in times:
            w.typed(sid, at, repo)
    return w.run()


SPREAD = "| project | direct |"


def overhead():
    w = shared(overhead=["shed", "dock"])
    check("the overhead goes to the other rows in proportion, and the total is kept", w.table(SPREAD),
          {"harbor": ["30 min", "1 h 30 min"], "mast": ["10 min", "30 min"], "all": ["40 min", "2 h 00 min"]})
    check("  its own total is printed", w.line("Overhead:"),
          "Overhead: 1 h 20 min on shed, dock, spread over the other rows in proportion to their time (×3.00).")
    check("  the main table is as it was", (w.main("shed")[2], w.main("all")[2]), ("1 h 00 min", "2 h 00 min"))
    w = shared(overhead=["shed", "dock", "harbor", "mast"], lines=[{"name": "Boats", "projects": ["buoy"]}])
    check("a week with no direct time prints the overhead unspread", (w.line("Overhead:"), w.table("| line |")["Boats"]),
          ("Overhead: 2 h 00 min on shed, harbor, dock, mast, not spread: no other project has any time.", ["—", "0 min", "—"]))
    check("with none configured there is no such table", shared().table(SPREAD), {})
    check("a bare string is refused", (shared(overhead="shed").code, "overhead is not a list" in shared(overhead="shed").text), (1, True))


def lines():
    umbrella = {"scopes": {"all": {"repos": ["*"]}}}
    w = Week(registry=umbrella, lines=[{"name": "All", "scopes": ["all"]}])
    w.typed("a", "10:00", "harbor")
    w.typed("a", "10:05", "harbor")
    w.typed("b", "11:00", str(w.person / "elsewhere"))
    w.typed("b", "11:10", str(w.person / "elsewhere"))
    table = w.run().table("| line |")
    check("a scope that takes every repo does not take the work outside the projects folder",
          (table["All"][1], table["everything else"][1]), ("5 min", "10 min"))
    reg = {"repos": {"harbor": {}, "mast": {}, "dock": {}},
           "scopes": {"quiet": {"repos": ["harbor", "mast"], "confidential": True}, "open": {"repos": ["dock"]}}}
    mine = [{"name": "The quiet one", "target": 20, "scopes": ["quiet"]}, {"name": "Docks", "target": 7.5, "scopes": ["open"]},
            {"name": "Conversations", "target": 5}, {"name": "Idle", "projects": ["buoy", "shed"]}]
    w = shared(registry=reg, overhead=["shed"], lines=mine)
    check("lines sum projects or scopes, a confidential scope's whole; one nothing measures says so", w.table("| line |"),
          {"The quiet one": ["20 h", "40 min", "1 h 20 min"], "Docks": ["7.5 h", "20 min", "40 min"],
           "Conversations": ["5 h", "not measured", "not measured"], "Idle": ["—", "0 min", "0 min"],
           "everything else": ["—", "0 min", "0 min"]})
    check("  and none of the scope's projects is named", [n for n in ("harbor", "mast") if n in w.text], [])
    w = shared(registry=reg, overhead=["mast", "shed"], lines=mine[:1])
    check("a project of a confidential scope is no overhead: its scope's row and line stay whole, and it is said",
          (w.main("(confidential #1)")[2], w.table(SPREAD)["(confidential #1)"][0], w.table("| line |")["The quiet one"][1],
           w.line("Overhead: 1 h"), "Overhead: 1 project of a confidential scope left out of it" in w.text, "mast" in w.text),
          ("40 min", "40 min", "40 min", "Overhead: 1 h 00 min on shed, spread over the other rows in proportion to their time (×2.00).", True, False))
    w = shared(registry=reg, lines=[{"name": "Part", "projects": ["mast"]}, {"name": "Gone", "scopes": ["nowhere"]}])
    check("a project of a confidential scope, or a scope that is not there, is not summed",
          (w.table("| line |"), "mast" in w.text, "names a project of a confidential scope" in w.text,
           "Line Gone is not measured: a scope it names is not in the registry." in w.text),
          ({"Part": ["—", "not measured", "not measured"], "Gone": ["—", "not measured", "not measured"],
            "everything else": ["—", "2 h 00 min", "—"]}, False, True, True))
    w = shared(registry={"scopes": {"talks": {"repos": []}}}, lines=[{"name": "Talks", "scopes": ["talks"]}])
    check("a scope that lists no repository measures nothing", (w.table("| line |")["Talks"], w.line("Line Talks")),
          (["—", "not measured", "not measured"], "Line Talks is not measured: a scope it names lists no repository."))
    w = shared(registry="{torn", overhead=["shed"], lines=mine[:1])
    check("overhead with a registry that does not read says why it is not spread", w.line("Overhead: "),
          "Overhead: not spread, the scopes cannot be read.")
    check("a registry that does not read measures no scope", (w.table("| line |")["The quiet one"], w.line("Line The quiet one")),
          (["20 h", "not measured", "not measured"], "Line The quiet one is not measured: the scopes cannot be read."))
    bad = [shared(lines=v) for v in ({"name": "x"}, [{"target": 3}], [{"name": "x", "target": "3"}], [{"name": "x", "projects": "mast"}],
                                      [{"name": "x", "project": ["mast"]}])]
    check("a line that does not read is refused", {(w.code, "lines is not a list" in w.text) for w in bad}, {(1, True)})


for case in (launchers, replies, clock, overhead, lines):
    case()
print("crew-report-hours: %s" % ("%d failed" % len(FAILED) if FAILED else "all passed"))
sys.exit(bool(FAILED))
