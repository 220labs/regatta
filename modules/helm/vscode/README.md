# regatta for VS Code

Regatta's board in a VS Code sidebar: what waits on you, in the order you act on it.

- **Board**: helm's board. When a published board URL is known (recorded in `state.json` by
  `helm board --deploy`, or in the regatta config dir's `helm/board-url` on a machine that does not
  deploy), a title-bar button and a top "Board on spacesheep" row open it (in Sheepfold's mirror
  tab when Sheepfold runs, else the browser); with none known, both stay hidden. Below that:
  sessions waiting on you, questions (one row per doc), pull requests to
  merge, work by hand and blocked work open; stalled runs, the lookout, the desk's intake, other people's, running,
  parked, ships and today's done closed. A click opens the page where a question is answered or a
  ship is followed.
- **New Idea…** (`regatta.idea`, in the command palette and the Board's title bar): a one-line text box; Enter files
  it in Sparks through `regatta helm idea`, and the answer says what became of it. The next box
  brings back a text that was refused or left in a box that closed. Filing starts nothing. A start word in the text counts
  only from a local window that has the focus, in a VS Code no agent's shell started; otherwise the idea is filed and asks.
- **Meetings**, where Regatta's navigator is installed: the meeting the navigator listens to and
  the next ones, with a status-bar nudge from five minutes before each.

Needs the `regatta` CLI ([Regatta](https://github.com/220labs/regatta)): `regatta` on `PATH`, the
clone `$REGATTA_HOME` names, or the one in the regatta config dir's `home` file; the `regatta.cli`
setting points elsewhere.

The board is read from the file helm's poll writes, whatever its age. `regatta helm board` reads
every repo's pull requests (over a minute), so the view asks it only on the refresh button, or,
while the view shows and there is no board file at all, at most every 30 minutes.

## With Sheepfold

[Sheepfold](https://github.com/220labs/sheepfold) lists coding-agent sessions. With both installed,
a board row about a session takes its title and mark from Sheepfold and goes to the session, and
Sheepfold's rows say what helm knows of them. Each finds the other at run time; neither needs the
other.

## Settings

| Setting | What it does |
| --- | --- |
| `regatta.cli` | the regatta CLI to run (empty: found as above) |
| `regatta.boardFile` | the board file helm's poll writes (empty: helm's default); `helm board` can write only one named `<dir>/overview/state.json` |
| `regatta.perSection` | rows a board section shows before its fold (5) |
| `regatta.nudges` | the meeting nudge in the status bar (on) |

A setting left unset here takes its value from Sheepfold 0.8.0's, which held these views
(`sheepfold.regatta.cli`, `sheepfold.regatta.boardFile`, `sheepfold.regatta.perSection`, `sheepfold.nudges`).

## Build

```bash
npm ci --ignore-scripts && npm run check
```

compiles, runs the unit tests (node:test, no VS Code needed) and packages `regatta-<version>.vsix`.

## Local window presence

The extension publishes whether its local window is focused and active, on changes and
every 15 seconds, for Helm's charterer notification probe. Samples contain only a time
and the two booleans, live under the regatta config dir's `state/helm/presence/`, and are
removed on deactivation. Readers discard samples older than 45 seconds. Remote extension
hosts publish no sample, and an install without the regatta config dir publishes none and creates nothing. This starts no model call and sends no notification.

## Focused time

For the daily report's count of the owner's time, the extension also keeps when its local window was
focused and in use: one line `{"start", "end", "top", "worktree"}` per spell, `top` a digest of the
checkout (16 hex digits of its path's sha256) and `worktree` the worktree's folder name where there is
one, appended to `state/helm/vscode-time/<yyyy-mm>.jsonl` under the regatta config dir (mode 0600). In use
means that VS Code calls the window active or, on a Mac, that keyboard, mouse or trackpad was touched in
the last 5 minutes: VS Code does not hear a webview (a chat panel) nor a scroll, so the extension asks
macOS how long input was still (`ioreg`'s `HIDIdleTime`, every 15 seconds while the window is focused). No
path, no file name and no text is written, nothing leaves the machine, and a remote host or an install
without the config dir writes nothing.
