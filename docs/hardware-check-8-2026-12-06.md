# Hardware check 8, 6 December 2026

Confirms version 0.4.0: the brightness slider on the lamps from the desktop and from Raymond's phone, and the two files that switch starting at sign-in on and off. **Every step matched what was expected.** Four small differences are listed under "Unexpected". None of them was a wrong command.

**The sign-in itself is still to come.** In step 18 the Startup shortcut was started by double-clicking it, not by signing in to Windows.

- **Version:** `govee_scenes 0.4.0` (uncommitted, on branch `brightness-and-autostart`)
- **Base commit:** `54f584e` ("Merge pull request #4 from raymondeilenstine-rgb/want-always-on")
- **Python:** 3.12.10 in `.venv`, the tool's own environment
- **Lamps:** all three, from the desktop (steps 7 to 14). The phone moved the slider only (step 15).

The user folder is written as `%USERPROFILE%` throughout.

## Result

- The slider multiplies what the scene gives each lamp, so lamps a scene sets apart stay apart. Two levels down, Reading's 90%, 90% and 30% became 49%, 49% and 16%, and the table lamps stayed clearly brighter than the floor lamp.
- It sends brightness and nothing else, once per move, when the slider is let go. No colour or power line followed a slider move.
- At the dimmest level on the dimmest scene (Embers at 5%, 5% and 3%), all three lamps stayed lit.
- On a running animation (Aurora) the slider brightened the lamps and the animation went on.
- After Lights off, and on a scene with no brightness (New effect), the slider sent nothing, kept the level and said so. No lamp came on.
- Starting the board sent nothing to the lamps, whether from `start-board.bat` or from the Startup shortcut. The shortcut opened the board minimized.
- `autostart-on.bat` and `autostart-off.bat` add and remove one shortcut in the Startup folder, and say which.
- The checks against the mock passed on their first run on Windows: 102 checks, 0 failed.

## Before the lamps (steps 1 to 5)

| Step | Command | Result |
|---|---|---|
| 1 | `git status --short`, `git branch --show-current` | On `want-always-on`, with the nine expected changed files (`CLAUDE.md`, `README.md`, `board/board.css`, `board/board.js`, `board/index.html`, `docs/wants.md`, `govee_scenes.py`, `scene_board.py`, `scenes.yaml`) and the four new ones (`autostart-off.bat`, `autostart-on.bat`, `tests/check_board.py`, `tests/mock_govee.py`). `--short` shows the last two as `tests/`, and `--untracked-files=all` named them. Nothing else |
| 2 | `git fetch origin`, `git switch main` | The changes carried over. "Your branch is up to date with 'origin/main'." |
| 2 | `git pull --ff-only origin main`, `git switch -c brightness-and-autostart` | "Already up to date.", then the new branch, on `54f584e` |
| 3 | `.venv\Scripts\python.exe tests\check_board.py` | "102 checks, 0 failed.", against a mock of Govee on `127.0.0.1` |
| 4 | `.\scenes --version` | `govee_scenes 0.4.0` |
| 4 | `.\scenes list` | 17 scenes, no warnings |
| 4 | `.venv\Scripts\python.exe scene_board.py --check` | See below |
| 5 | `.\scenes status` | "Cloud requests in the current 24h window: 18 of 9000 budgeted (Govee's cap is 10000)." |

```
Scene board 0.4.0
  Python 3.12.10: %USERPROFILE%\Documents\GitHub\govee-scenes\.venv\Scripts\python.exe
  17 scenes from scenes.yaml, for 3 lamps.
  Govee requests left today: 8982 of 9000.
  Answers to these names only: 127.0.0.1, localhost, desktop-lg4fdn2.tailc45974.ts.net.
  Brightness slider: 9 levels, from 0.3 to 2 times what a scene says. It starts at the middle: as written.
  Check only: it would listen on http://127.0.0.1:8377/ and nowhere else.
```

## The slider at the desktop (steps 6 to 14)

Raymond started the board with `start-board.bat`. The board's window lines below are the ones Raymond pasted. "Count" is the day's request count, read from `/api/state`.

| Step | What was done | The board's window | What Raymond reported | What was read |
|---|---|---|---|---|
| 6 | Double-click `start-board.bat`, open http://127.0.0.1:8377/ | — | The lamps didn't change when the board started | At 10:45:21: level 0 ("as written"), no current scene, nothing running. Count 18 |
| 7 | Tap Reading, then minus twice | Reading as written at 10:45:55: power on ×3, white 3000K on the table lamps, `#FF9A1F` on the floor lamp, then 90%, 90%, 30%. First minus: 67%, 67%, 22% ("1 level dimmer", 10:45:59). Second: 49%, 49%, 16% ("2 levels dimmer", 10:46:01). Only brightness after the scene's own lines | All three lamps dimmed, and the table lamps stayed clearly brighter than the floor lamp | Level −2, current scene Reading. Count 33 |
| 8 | Drag to the far left and let go, then to the far right | 27%, 27%, 9% ("4 levels dimmer", 10:47:12), then 100%, 100%, 60% ("4 levels brighter", 10:47:18). One set of lines for each | "Dim, then bright" | Level +4. Count 39: two sends of three |
| 9 | Slider back to the middle | 90%, 90%, 30% ("as written", 10:47:58) | — | Count 42 |
| 10 | Tap Embers, drag to the far left, then back to the middle | Embers as written at 10:48:33: power on ×3, `#FF1A0A`, `#FF4A1C` and `#FF9A1F`, then 15%, 15%, 10%. Far left: 5%, 5%, 3% (10:48:36). Middle: 15%, 15%, 10% (10:49:17) | All three lamps still visibly lit at 5%, 5% and 3% | Count 57 |
| 11 | Choose 30 min, tap Aurora, tap plus once, then Stop | "Aurora started for 30 minutes" at 10:49:54, 45% on all three, then one colour line a minute. "Brightness (1 level brighter) sent to Govee" at 10:54:19. "Aurora stopped" at 10:55:08 | The lamps changed from Embers' reds when Aurora started. No single colour step could be seen (see "Unexpected", 1). After plus the lamps brightened and went on stepping to new colours | At 10:55:06: Aurora running, level +1. Count 114. Stop sent nothing |
| 12 | Tap Lights off, move the slider to "2 levels dimmer", then tap Sunset | "Lights off sent to Govee" (10:55:56). "Brightness (as written) kept for the next scene you tap" (10:56:01), then "(1 level dimmer)" (10:56:02) and "(2 levels dimmer)" (10:56:03). "Sunset sent to Govee, 2 levels dimmer" (10:56:15): power on ×3, `#FF9A1F`, `#FF2D78` and `#7A3CFF`, then 30%, 30%, 30% | No lamp came on while the slider moved | Count 126: 3 for Lights off and 9 for Sunset, so the three slider moves sent nothing |
| 13 | Tap New effect, move the slider | "New effect sent to Govee, 2 levels dimmer" (10:57:05): power on ×3 and DIY scene "New effect" ×3. "Brightness (3 levels dimmer) kept. New effect gives its lamps no brightness to change" (10:57:10) | — | — |
| 14 | Slider back to the middle | "Brightness (as written) kept. New effect gives its lamps no brightness to change" (10:57:47) | — | At 10:58:07: level 0. Count 132 |

## The phone (step 15)

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 15 | Open the board on the phone with Tailscale on. Drag the slider with a thumb, try minus and plus, move it while watching the desktop page, then put it back in the middle | The phone showed the same level as the desktop. Thumb drag, minus and plus all worked. The desktop page followed within about five seconds | At 10:59:05: level 0, last "Brightness (as written) kept" at 10:58:50. Count still 132. New effect was the current scene, so the phone's moves sent nothing to the lamps |

## Starting at sign-in (steps 16 to 20)

Raymond ran both autostart files himself. The session ran neither, and only checked whether the shortcut was in the Startup folder.

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 16 | Double-click `autostart-on.bat` | "Added: %USERPROFILE%\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\Bedroom lamps - scene board.lnk", then that the board now starts at each sign-in in a minimized window, and that it had not been started now | — |
| 17 | `Test-Path (Join-Path ([Environment]::GetFolderPath('Startup')) 'Bedroom lamps - scene board.lnk')` | — | `True` |
| 18 | Close the board's window. Win+R, `shell:startup`, double-click the shortcut | The window opened minimized on the taskbar. The lamps didn't change | One board running, started at 11:01:14 by `cmd.exe /c start-board.bat`, then `.venv\Scripts\python.exe scene_board.py`. `GET /` answered 200. `/api/state` at 11:01:46: level 0, no current scene, no last action |
| 19 | Double-click `autostart-off.bat`, then `autostart-on.bat` again | "Removed: %USERPROFILE%\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\Bedroom lamps - scene board.lnk" and "The scene board no longer starts by itself." Then "Added: ...", as in step 16 | Step 17's command: `False` after off, `True` after on |
| 20 | `.\scenes status` | — | "Cloud requests in the current 24h window: 159 of 9000 budgeted (Govee's cap is 10000)." |

## Requests

The check used 114 requests, from 18 to 132 in `.govee_budget.json`. Between steps 15 and 18 Raymond tapped scenes of his own, outside the check, which used 27 more, to 159. Every request matches a tap.

| What was tapped | Requests | Count after |
|---|---|---|
| Start (step 5) | — | 18 |
| Reading | 9 | 27 |
| Minus, minus | 2 × 3 | 33 |
| Far left, far right | 2 × 3 | 39 |
| Middle | 3 | 42 |
| Embers | 9 | 51 |
| Far left, middle | 2 × 3 | 57 |
| Aurora (30 min), stopped after 5 minutes 14 seconds: start 6, then 16 colour steps × 3, and plus 3 | 57 | 114 |
| Lights off | 3 | 117 |
| The slider three times with no current scene | 0 | 117 |
| Sunset, 2 levels dimmer | 9 | 126 |
| New effect | 6 | 132 |
| The slider twice on New effect, and the phone's moves | 0 | 132 |
| Raymond's own scenes, between steps 15 and 18 | 27 | 159 |
| The board's start from the shortcut, and both autostart files | 0 | 159 |

Aurora's own lines agree: "cloud requests today" read 66 at 00:00:01, then 75, 84, 93 and 102, and 114 at 00:05:02. That last minute had nine colour requests plus the three brightness requests of the plus.

The session sent the board only GET requests: `/api/state` and, in step 18, `/`. It sent no POST request. It sent nothing to Govee. `tests\check_board.py` talks to a mock on `127.0.0.1`, `scene_board.py --check` doesn't listen or send, and `.\scenes status` reported the count without changing it.

## Unexpected

1. **One colour step of Aurora is too small to see.** Step 11 says to wait for one colour step. Raymond watched for about two minutes and saw none. Aurora was stepping: the count rose by 9 a minute, one step every 20 seconds on each of three lamps. The window prints only one line a minute (`govee_scenes.py:1217`). Aurora goes round four colours in 600 seconds, so each step is a thirtieth of the way, and neighbouring shades are close: in its first two minutes the left lamp went from `#2DFFB3` to `#19E9B3` to `#07D3B4`. The lamps did change at the start, from Embers' dim reds to Aurora's colours. Raymond tapped plus 4 minutes 25 seconds in.
2. **During an animation the window doesn't show the slider's percentages.** While Aurora ran, the window printed "Brightness (1 level brighter) sent to Govee" but not the three per-lamp lines, because the board keeps single commands quiet while an animation runs. By the slider's scale the lamps went to 54% (45 × 2^¼, rounded). The count shows three brightness requests went out with it. The mock checks cover the numbers on a running scene.
3. **New effect's line names a level that changed nothing.** The window said "New effect sent to Govee, 2 levels dimmer", but New effect gives its lamps no brightness, so the level had nothing to act on. This is a wording nit only: the commands were right.
4. **27 requests outside the check.** Between steps 15 and 18 the count went from 132 to 159, because Raymond tapped scenes of his own in that time. During step 18 the session confirmed that only one board was running. The session also read `autostart-on.bat` and `start-board.bat`: neither talks to Govee.

## Notes

- Lights off prints one line, "Lights off sent to Govee", and no per-lamp power lines. The count shows its three requests.
- Raymond gave step 12's answer, that no lamp came on, at step 19.
- In step 18's process list, `.venv\Scripts\python.exe` starts `%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe scene_board.py`. This is how the `python.exe` of a Windows virtual environment runs: it hands over to the Python it was made from, with `.venv`'s packages. `--check` names `.venv` as the Python.
- `__pycache__` holds `govee_scenes.cpython-314.pyc`, written on 29 November at 18:43 by Python 3.14, not `.venv`. It is older than this check, and nothing in this check ran on 3.14. Git ignores it, and it was left alone.

## State left behind

- On branch `brightness-and-autostart`. No file was edited except this report.
- Starting at sign-in is switched on: `Bedroom lamps - scene board.lnk` is in the Startup folder (step 19). Signing in to Windows with it there hasn't been tried yet.
- The board is running from that shortcut, in a minimized window started at 11:01:14. It is at level 0, with nothing running. The lamps show the last scene Raymond tapped before step 18.
- Tailscale Serve was on, because the phone reached the board in step 15. The session ran no Tailscale command.
- The key wasn't read or printed. `.env` wasn't opened, and `.govee_budget.json` was read only for its request count.
