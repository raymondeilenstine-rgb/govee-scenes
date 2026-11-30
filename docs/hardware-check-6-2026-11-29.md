# Hardware check 6, 29 November 2026

Confirms version 0.3.0 and the scene board at the desktop. It took two attempts.

- **First attempt:** stopped at step 5. Double-clicking `start-board.bat` gave a Python with no PyYAML, so the board didn't start.
- **Between the attempts:** the tool got its own Python environment, `.venv` in this folder (decision 28). `start-board.bat` and `scenes.bat` run `.venv\Scripts\python.exe` and nothing else, so the tool no longer goes near the trading-agent environment.
- **Second attempt:** every step passed. Each tap sent what its scene defines, the lamps showed it, and the request count matches the taps exactly.

The user folder is written as `%USERPROFILE%` and the local programs folder as `%LOCALAPPDATA%` throughout.

## First attempt

Meant to confirm version 0.3.0 and the scene board at the desktop. **It stopped at step 5: the board didn't start.** Nothing was committed.

- **Version:** `govee_scenes 0.3.0` (uncommitted, on branch `scene-board`)
- **Base commit:** `cef3bd2` ("Merge pull request #1 from raymondeilenstine-rgb/readme-rules-wants")
- **Lamps:** not touched in this check

### Result

- Double-clicking `start-board.bat` gave a Python with no PyYAML, so the board stopped before it loaded anything.
- The checks before the lamps (steps 1 to 4) passed, but they ran on a different Python from the one a double-click gets (see "Why it failed").
- Nothing was sent to Govee, the lamps weren't touched, and nothing listened on port 8377.

### Before the lamps (steps 1 to 4)

| Step | Command | Result |
|---|---|---|
| 1 | `git status --short`, `git branch --show-current` | On `main`, with the six expected changed files and three expected untracked entries, and nothing else |
| 2 | `git fetch origin` | `main` level with `origin/main` (0 ahead, 0 behind) |
| 3 | `git switch -c scene-board` | Switched to the new branch |
| 4 | `py govee_scenes.py --version` | `govee_scenes 0.3.0` |
| 4 | `py govee_scenes.py list` | 17 scenes, no warnings |
| 4 | `py scene_board.py --check` | See below |

```
Scene board 0.3.0
  17 scenes from scenes.yaml, for 3 lamps.
  Govee requests left today: 8649 of 9000.
  Answers to these names only: 127.0.0.1, localhost.
  Check only: it would listen on http://127.0.0.1:8377/ and nowhere else.
```

### At the desktop

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 5 | Double-click `start-board.bat` | The window said `PyYAML is required:  pip install pyyaml`, then `The board has stopped. Press any key to close this window.` No firewall prompt was mentioned. | — |
| 6 | `netstat -an \| findstr 8377` | — | No lines: nothing listening on 8377 |
| 7 to 16 | Not run | — | — |

Steps 7 to 16 need a running board, so none of them could start.

### Why it failed

`start-board.bat` runs `py scene_board.py`. The `py` launcher's choice of Python depends on whether a virtual environment is active:

| Where `py` was run | Python it ran | PyYAML |
|---|---|---|
| The Claude Code session (steps 1 to 4) | 3.12.10 in another project's virtual environment, `%USERPROFILE%\Documents\GitHub\GitRepo\trading-agent\trader-agent-venv`, set through `VIRTUAL_ENV` | 6.0.3 |
| A double-click from the folder, with no virtual environment | 3.14.7, `%LOCALAPPDATA%\Programs\Python\Python314` (this choice was checked in the session by clearing `VIRTUAL_ENV`) | Not installed |
| `py -3.12`, the system 3.12 | 3.12.10, `%LOCALAPPDATA%\Programs\Python\Python312` | Not installed |

PyYAML is the only package the tool and the board need from outside Python's standard library.

[Check 1](hardware-check-2026-11-29.md) recorded "Python 3.12.10, PyYAML 6.0.3". That is exactly the trading-agent virtual environment, so the earlier checks seem to have run through it too. This check was the first time the tool was started from outside a Claude Code session.

### Unexpected

1. **The board doesn't start with a double-click.** The Python that a double-click gets has no PyYAML.
2. **The checks so far used another project's Python.** Every `py` command in the Claude Code session runs in the trading-agent virtual environment. Whether that environment counts as part of the agent system, CLAUDE.md section 4 rule 3, is for Raymond to say.
3. **The error's advice may not work.** The message says `pip install pyyaml`, but plain `pip` can install into a different Python from the one `py` picks. The README's `py -m pip install -r requirements.txt` sends PyYAML to whichever Python `py` picks in the window where it is run. Run inside a terminal with the trading-agent environment active, it installs into that environment.

### State left behind

- On branch `scene-board`, created from `main` at `cef3bd2`. Nothing is staged or committed, and nothing was pushed.
- No file was edited except this report.
- No request went to Govee during steps 5 to 16, and the board was never reached, so its `/api/state` was never read.
- Step 16 (`py govee_scenes.py status`) wasn't run. With no board run, there was no request count to note, and it would have run in the same virtual environment.

## The tool's own environment

Run in the Claude Code session before the second attempt. The step numbers here and below are the second attempt's own.

| Step | Command | Result |
|---|---|---|
| 1 | `git status --short`, `git branch --show-current` | On `scene-board`, with the six expected changed files, the five expected untracked entries (`board/`, `scene_board.py`, `start-board.bat`, `scenes.bat`, this report), and nothing else |
| 2 | `py -3.12 -m venv .venv` | No output. The only use of `py` in this attempt |
| 3 | `.venv\Scripts\python.exe -c "import sys; print(sys.version); print(sys.prefix); print(sys.base_prefix)"` | 3.12.10. Prefix `%USERPROFILE%\Documents\GitHub\govee-scenes\.venv`. Base prefix `%LOCALAPPDATA%\Programs\Python\Python312`, the machine's own 3.12, not another project's |
| 4 | `.venv\Scripts\python.exe -m pip install -r requirements.txt` | Installed **PyYAML 6.0.4**. pip offered its own upgrade (25.0.1 to 26.3), which wasn't taken |
| 5 | `git status --short` | `.venv` doesn't appear |
| 6 | `.\scenes --version` | `govee_scenes 0.3.0` |
| 6 | `.\scenes list` | 17 scenes, no warnings |
| 6 | `.venv\Scripts\python.exe scene_board.py --check` | See below. The Python line names `.venv`, there's no line starting `note:`, it says "17 scenes" and "nowhere else" |

```
Scene board 0.3.0
  Python 3.12.10: %USERPROFILE%\Documents\GitHub\govee-scenes\.venv\Scripts\python.exe
  17 scenes from scenes.yaml, for 3 lamps.
  Govee requests left today: 8649 of 9000.
  Answers to these names only: 127.0.0.1, localhost.
  Check only: it would listen on http://127.0.0.1:8377/ and nowhere else.
```

## Second attempt, at the desktop

Raymond made every tap, from the browser on the desktop. The session sent the board only GET requests for `/api/state`. It sent nothing to Govee: the only tool commands it ran were `.\scenes apply sunset --dry-run` (to list Sunset's commands) and `.\scenes status`, and neither changed the request count.

### Steps

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 7 | Double-click `start-board.bat` | The window said `Scene board 0.3.0`, `Python 3.12.10: %USERPROFILE%\Documents\GitHub\govee-scenes\.venv\Scripts\python.exe`, 17 scenes for 3 lamps, 8649 of 9000 requests left, `Open on this computer:  http://127.0.0.1:8377/`, "It listens on this computer only. A phone reaches it through Tailscale Serve." No firewall prompt was mentioned. | — |
| 8 | `netstat -an \| findstr 8377` | Before this step Raymond had closed the board window by accident. He started it again, and it showed the same text. | First try: no lines, no Python process, `/api/state` refused (see "Unexpected", 1). After the restart: one line, `TCP 127.0.0.1:8377 0.0.0.0:0 LISTENING`. `/api/state`: nothing running, nothing sent yet, 8649 left |
| 9 | Open http://127.0.0.1:8377/ | Screenshots: the title "Bedroom lamps" and "Tap a scene to send it to the lamps."; Colours (8 tiles), Lamp effects (6), Moving (3) with "Run for 30 min / 1 hour / 2 hours", 1 hour selected; the footer "8,649 of 9,000 Govee requests left today." and "'Sent' means Govee accepted the command. Look at the lamps to be sure."; a Lights off bar pinned to the bottom of the window. No Stop button, which shows only while an animation runs. | 17 tiles, the same as `scenes list` |
| 10 | Tap Sunset | The lamps matched the tile. The page said "Sunset sent to Govee at 7:03 PM." and the tile "Sent at 7:03 PM". About 1 second. | `last`: apply sunset, ok, "Sunset sent to Govee" |
| — | Raymond's own taps | Ocean and Sunset again (19:03); then Ocean, Aurora (1 hour), Campfire, Wind down, Embers and Sunset (19:06 to 19:07) | The board window shows each new tap stopping the animation before it: "Aurora stopped" then "Campfire started", and "Campfire stopped" before Wind down |
| 11 | Tap Reading | The lighting was correct. 2 to 3 seconds. The page said "Reading sent to Govee at 7:10 PM." | `last`: apply reading, ok. Count +9 |
| 11 | Tap Fireside | The Fire effect on all three lamps. The page said "Fireside sent to Govee at 7:11 PM." The time it took wasn't given. | `last`: apply fireside, ok. Count +9. The window shows `built-in scene "Fire"` sent to each lamp |
| — | Raymond's own tap | Woodland (19:12:55) | Count +9 |
| 12 | Choose 30 min, tap Aurora | Aurora was tapped first at the 1-hour default (19:13:02). Then 30 min was chosen and Aurora tapped again (19:13:42). The page said "Aurora is running until 7:43 PM", and the Stop button showed. After a minute the colours had changed, "but it wasn't smooth, they simply changed colors" (see "Unexpected", 3). | `running`: aurora, from 19:13:42 to 19:43:42, so 30 minutes. `last`: "Aurora stopped", the 1-hour run ended by the second tap. The window logs colour steps at 00:00:01, 00:01:01 and 00:02:01, for example the left table lamp `#2DFFB3`, `#19E9B3`, `#07D3B4` |
| 13 | Tap Stop | The page said "Aurora stopped at 7:17 PM". The lamps held still. | `running`: none. `last`: "Aurora stopped" at 19:17:34. The count stayed at 513 |
| 14 | Tap Campfire, then Ocean | The lamps showed Ocean and stayed still. | `running`: none. `last`: "Ocean sent to Govee" at 19:19:24. Count 531 (Campfire's start-up and one colour step, then Ocean) |
| 15 | Tap Lights off | All three went off. The page said "Lights off sent to Govee at 7:21 PM". | `last`: off, ok, at 19:21:20. Count 534, exactly 3 more (one power-off per lamp), so nothing else was sent between Ocean and Lights off |
| 16 | Double-click `start-board.bat` again | The second window printed the same opening lines with 8466 left, then `error: could not listen on 127.0.0.1:8377 ([WinError 10048] Only one usage of each socket address (protocol/network address/port) is normally permitted). Is the board already running?` and "The board has stopped. Press any key to close this window." | Still one LISTENING line, on `127.0.0.1:8377`, plus the browser's open connection to it. The first board still answered, and nothing had been sent |
| 17 | Close the first board window | After about ten seconds the page said "The board is not answering. Check that it is running on the desktop and that Tailscale is on." | That is the page's message for an unreachable board (`board/board.js:164`). Nothing on 8377, and no board process left |
| 18 | `.\scenes status` | — | "Cloud requests in the current 24h window: 534 of 9000 budgeted (Govee's cap is 10000)." The status command used none |

### Requests

The board used 183 requests between 19:03 and 19:21, from 351 to 534 in `.govee_budget.json`. Every one matches a tap in the board window. A still scene costs 9: power, then colour, white or effect, then brightness, on each of the three lamps. An animation costs 6 to start (power and brightness) and then 3 per 20-second colour step.

| What was tapped | Requests | Count after |
|---|---|---|
| Board started | — | 351 |
| Sunset, Ocean, Sunset | 3 × 9 | 378 |
| Ocean | 9 | 387 |
| Aurora (1 hour), stopped after 3 seconds by Campfire | 6 + 3 | 396 |
| Campfire (1 hour), stopped after 12 seconds by Wind down | 6 + 3 | 405 |
| Wind down, Embers, Sunset, Reading, Fireside, Woodland | 6 × 9 | 459 |
| Aurora (1 hour), stopped after 40 seconds by the second Aurora | 6 + 2 × 3 | 471 |
| Aurora (30 min), stopped after 3 minutes 52 seconds by Stop | 6 + 12 × 3 | 513 |
| Campfire, stopped by Ocean before its second step | 6 + 3 | 522 |
| Ocean | 9 | 531 |
| Lights off | 3 | 534 |

Aurora's rate, 3 requests every 20 seconds, is the "about 540 requests an hour" the board printed when it started.

### Unexpected

1. **The board window was closed by accident before step 8.** The first `netstat` found nothing, no Python process was running, and `/api/state` was refused. The session could see the machine's other 36 listening sockets, so nothing was hidden from it. Raymond said he'd closed the window by accident, started the board again, and step 8 then passed. Not a fault of the board.
2. **Tracebacks in the board window.** Three `ConnectionResetError: [WinError 10054] An existing connection was forcibly closed by the remote host` tracebacks appeared. Each was raised in `http.server` while it waited for a second request on a connection kept open for reuse (the board speaks HTTP/1.1, `scene_board.py:376`). All three came from the session's own reads of `/api/state`, at 18:56, 19:04 and 19:08. Windows PowerShell 5.1's `Invoke-WebRequest` keeps its connection open, and when its process exits, Windows resets that connection. A read made on purpose to test this added exactly one traceback. Reads with `-DisableKeepAlive` from 19:11 on added none. The board kept serving each time, and neither the lamps nor the page were affected. For whoever works on the board next: it prints a full traceback whenever a client drops a kept-open connection, so other clients that drop connections abruptly may fill the window the same way.
3. **Animated scenes change in steps, not fades.** Over Govee's cloud API each lamp gets a new colour every 20 seconds, so Aurora's colours jump rather than drift. This is how animation over the cloud is built: the board window says "Switch on LAN Control for those lights in the Govee Home app for smooth, unlimited fades." But Aurora's description, "drift slowly", may lead Raymond to expect fades.
4. **The process listening on 8377 is the base Python.** The socket's owner is `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`. Its parent is `.venv\Scripts\python.exe`, and that one's parent is the `cmd.exe` running `start-board.bat`. On Windows a venv's `python.exe` is a small launcher that starts the base interpreter with the venv's packages, so this is expected. The board's own Python line names `.venv`.

### State left behind

- On branch `scene-board`. `.venv` exists in this folder and doesn't appear in `git status`.
- The board isn't running. The lamps are off (Lights off at 19:21).
- No file was edited except this report. Nothing was pushed.
- The key wasn't read or printed. `.env` wasn't opened, and `.govee_budget.json` was read only for its request count.
