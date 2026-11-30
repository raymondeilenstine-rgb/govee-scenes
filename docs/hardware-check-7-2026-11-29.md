# Hardware check 7, 29 November 2026

Confirms version 0.3.1 at the desktop, and the scene board from Raymond's phone through Tailscale Serve. **Every step passed.**

- **Version:** `govee_scenes 0.3.1` (uncommitted, on branch `phone-and-031`)
- **Base commit:** `a902971` ("Merge pull request #2 from raymondeilenstine-rgb/scene-board")
- **Python:** 3.12.10 in `.venv`, the tool's own environment
- **Tailscale name Serve gave:** `desktop-lg4fdn2.tailc45974.ts.net`, so the phone address is `https://desktop-lg4fdn2.tailc45974.ts.net/`
- **Lamps:** all three, from the desktop (step 7) and from the phone (steps 13 to 15)

The user folder is written as `%USERPROFILE%` throughout.

## Result

- 0.3.1 no longer prints a traceback when a client drops a kept-open connection. Three reads that each caused one in check 6 caused none.
- An animation now says "Over the cloud each light steps to its next colour. It does not fade." and gives no advice about LAN Control.
- Through Serve the phone shows the board, sends scenes, stops an animation and turns the lights off. With Tailscale off the page doesn't load. The board's own port, 8377, can't be reached over the tailnet.
- The board still listens on `127.0.0.1:8377` only.
- The page works from a home-screen icon, full-screen.

## Before the lamps (steps 1 to 4)

| Step | Command | Result |
|---|---|---|
| 1 | `git status --short`, `git branch --show-current` | On `main`, with the four expected changed files (`README.md`, `govee_scenes.py`, `scene_board.py`, `scenes.yaml`) and nothing else |
| 2 | `git fetch origin` | `main` level with `origin/main` (0 ahead, 0 behind) |
| 3 | `git switch -c phone-and-031` | Switched to the new branch |
| 4 | `.\scenes --version` | `govee_scenes 0.3.1` |
| 4 | `.\scenes list` | 17 scenes, no warnings. The moving scenes now say "step": Aurora "a new shade every 20 seconds", Campfire "every 45 seconds", Tide "step through blues together" |
| 4 | `.venv\Scripts\python.exe scene_board.py --check` | See below |

```
Scene board 0.3.1
  Python 3.12.10: %USERPROFILE%\Documents\GitHub\govee-scenes\.venv\Scripts\python.exe
  17 scenes from scenes.yaml, for 3 lamps.
  Govee requests left today: 8466 of 9000.
  Answers to these names only: 127.0.0.1, localhost.
  Check only: it would listen on http://127.0.0.1:8377/ and nowhere else.
```

## Version 0.3.1 at the desktop (steps 5 to 7)

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 5 | Double-click `start-board.bat`, open http://127.0.0.1:8377/ | The page was up. The window said `Scene board 0.3.1`, named `.venv`, 8466 of 9000 left, and "Answers to these names only: 127.0.0.1, localhost." | — |
| 6 | Three reads of `/api/state` with a kept-open connection, each from its own Windows PowerShell 5.1 process (19:45:43 to 19:45:44), the way that caused one traceback per read in check 6 | No traceback in the board window | All three answered: nothing running, nothing sent, 8466 left. 0.3.1's `handle_error` (`scene_board.py:373`) stays quiet on `ConnectionError` and `TimeoutError` and prints anything else in full |
| 7 | Choose 30 min, tap Aurora, then Stop | The window printed `Scene "aurora" - All three lights step through greens, blues and violet, a new shade every 20 seconds`, then `Over the cloud each light steps to its next colour. It does not fade.` and no line about LAN Control. After Stop: `Animation ended: stopped.`, `19:48:46  Aurora stopped`. The lamps held still. | `running`: none. `last`: "Aurora stopped" at 19:48:46 |

## The phone (steps 8 to 18)

Raymond ran the Tailscale commands in his own PowerShell window. The session ran none of them.

| Step | What was done | What Raymond reported | What was read |
|---|---|---|---|
| 8 | `tailscale serve --bg 8377`, by Raymond | First run: "Serve is not enabled on your tailnet.", with a link to `login.tailscale.com` to enable it. Raymond enabled it through the link. Second run: "Success. Available within your tailnet: `https://desktop-lg4fdn2.tailc45974.ts.net/` `\|-- proxy http://127.0.0.1:8377`. Serve started and running in the background. To disable the proxy, run: `tailscale serve --https=443 off`" | Serve, not Funnel: "Available within your tailnet" |
| 9 | Edit `scenes.yaml` | — | Line 48 is now `  hosts: ["desktop-lg4fdn2.tailc45974.ts.net"]`. Nothing else changed. `scene_board.py --check` answers to `127.0.0.1, localhost, desktop-lg4fdn2.tailc45974.ts.net` and still says "nowhere else" |
| 10 | Close the board window, double-click `start-board.bat` | The window said "Answers to these names only: 127.0.0.1, localhost, desktop-lg4fdn2.tailc45974.ts.net." | — |
| 11 | `netstat -an \| findstr 8377` | — | One LISTENING line, `TCP 127.0.0.1:8377 0.0.0.0:0 LISTENING`, plus the desktop browser's open connection to it. Nothing on any other address |
| 12 | Open `https://desktop-lg4fdn2.tailc45974.ts.net/` in Chrome on the phone, Tailscale on | "Everything looks good on the mobile link" | — |
| 13 | On the phone, tap Sunset | The lamps looked correct, the page message looked correct, about 2 seconds | `last`: "Sunset sent to Govee" at 19:58:54. Count +9 |
| 14 | On the phone, choose 30 min, tap Campfire, wait for one colour change, tap Stop | First: all working. Stop hadn't been tapped yet (see "Unexpected", 2). Once Stop was tapped the page said "Campfire stopped at 8:02 PM" and the lamps held still. | Campfire ran from 19:59:42 (until 20:29:42, 30 minutes) to "Campfire stopped" at 20:02:30. The count stopped rising after Stop |
| 15 | On the phone, tap Lights off | All three went off, and the page said so | `last`: "Lights off sent to Govee" at 20:03:09. Count +3 |
| 16 | Tailscale off on the phone, reload; then on, reload | Didn't load with Tailscale off. Loaded with it on | — |
| 17 | Open `http://desktop-lg4fdn2.tailc45974.ts.net:8377/` on the phone, Tailscale on | Didn't load: "This site can't be reached" | The board listens on `127.0.0.1` only, so its own port isn't reachable over the tailnet, only through Serve |
| 18 | Add the page to the home screen from Chrome's menu, open it from the icon | It opened and "looks great", with no Chrome address bar. No traceback, and no "a request failed in a way the board did not expect" line, in the board window during the phone steps | — |
| 19 | `.\scenes status` | — | "Cloud requests in the current 24h window: 576 of 9000 budgeted (Govee's cap is 10000)." |

## Requests

The check used 42 requests, from 534 to 576 in `.govee_budget.json`. Every one matches a tap.

| What was tapped | Requests | Count after |
|---|---|---|
| Start (end of check 6) | — | 534 |
| Aurora (30 min, desktop), stopped after 27 seconds | 6 + 2 × 3 | 546 |
| Sunset (phone) | 9 | 555 |
| Campfire (30 min, phone), stopped after 2 minutes 48 seconds | 6 + 4 × 3 | 573 |
| Lights off (phone) | 3 | 576 |

The session sent the board only GET requests for `/api/state`: the three in step 6 with keep-alive on, and the rest with it off. It sent nothing to Govee: `scene_board.py --check` doesn't listen or send, and `.\scenes status` left the count at 576.

## Unexpected

1. **Serve wasn't enabled on the tailnet.** The first `tailscale serve --bg 8377` stopped with a link to enable it, and Raymond enabled it. Serve's address uses an HTTPS certificate from Let's Encrypt, so the name `desktop-lg4fdn2.tailc45974.ts.net` appears in public Certificate Transparency logs. The board is still reachable only from inside the tailnet (steps 16 and 17).
2. **Step 14 was first reported before Stop was tapped.** `/api/state` still showed Campfire running at 20:01:53 and 20:02:03, with the count rising. Raymond said he hadn't tapped Stop yet. He tapped it at 20:02:30, and the board stopped Campfire at once. Not a fault of the board.

## Notes

- Raymond's PowerShell window for the Tailscale commands had another project's virtual environment active (`trader-agent-venv`). `tailscale` doesn't use Python, so this made no difference here. The board and the tool ran only on `.venv`.
- Step 12 and step 13's page message were reported as "looks good" and "looks correct", without the exact wording.

## State left behind

- On branch `phone-and-031`. No file was edited except line 48 of `scenes.yaml` and this report.
- The board is still running on `127.0.0.1:8377`. Nothing is animating, and the lamps are off (Lights off at 20:03:09).
- Tailscale Serve is still on, in the background, proxying `https://desktop-lg4fdn2.tailc45974.ts.net/` to `http://127.0.0.1:8377`. Raymond turns it off with `tailscale serve --https=443 off`.
- The key wasn't read or printed. `.env` wasn't opened, and `.govee_budget.json` was read only for its request count.
