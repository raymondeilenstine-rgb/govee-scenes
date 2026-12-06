# Rules for Claude sessions in this repository

`govee-scenes` is a command-line tool that Raymond runs by hand to set lighting
scenes on the three Govee lamps in his bedroom. It is his own tool. It is not
part of his agent system, and none of that system's machinery applies here.

These rules restate Raymond's rulings of 2026-11-29 (batch BT, recorded in the
`agent-system` repository by pull request #107) and this tool's own decisions.
They are complete as written, so there is nothing to read outside this
repository. If a request conflicts with a rule, stop and say which rule. Do not
work around it.

## 1. The key and other secrets

- Never read, print, edit, copy or move `.env`. The Govee API key lives there
  and nowhere else.
- No secret enters the repository: not in a file, a commit message, a report or
  a pull request.
- `.env`, `.govee_devices.json` and `.govee_budget.json` stay untracked. Leave
  their lines in `.gitignore`.
- Before every commit:
  1. Stage files by exact name. Never `git add -A` or `git add .`.
  2. Show `git diff --cached --stat`.
  3. Search the staged changes for anything shaped like a key (hex in groups of
     8-4-4-4-12). On a match, unstage and stop.

## 2. Publishing

- `git` and `gh` on this machine are signed in as the machine account
  `raymondeilenstine-agents`. Publish as that account.
- Changes reach `main` only through a pull request. Work on a branch, push the
  branch, and open the pull request.
- Raymond approves and merges on GitHub. Never approve or merge a pull request,
  and never push to `main`.
- Never force-push.
- No git client on this machine is signed in as Raymond. Do not sign one in,
  and do not suggest it.
- Leave the repository's settings, ruleset and collaborators alone.

## 3. Who chooses a scene

- Run a scene only when Raymond is in the session and asks for it.
- Nothing may choose a scene for him. Do not build anything that picks among
  scenes, whatever it reads to pick: the clock, the weather, a sensor, a
  calendar, a model's output or chance.
- A timer or phone shortcut that Raymond sets himself may start one scene he
  named. It picks nothing.
- An animation inside one scene (`mode: cycle` or `mode: shuffle`) is part of
  that scene and is fine.
- Nothing of the agent system starts a scene or calls this tool. That changes
  only by a ruling of Raymond's, recorded in `agent-system`.

## 4. The scene board

`scene_board.py` serves the scenes as a page of tiles. Raymond lifted the hold
on it on 2026-11-29 (decisions 21 to 27). It is his remote, and it stays his
remote only while these four things hold:

1. It lives and runs in this repository.
2. It listens on `127.0.0.1` only. His phone reaches it through Tailscale
   Serve, which stays inside the tailnet. Never bind `0.0.0.0`, the home
   network's address or the tailnet's address, and never add a setting that
   could.
3. It reads and holds nothing of the agent system's.
4. Nothing of the agent system calls it.

When working on the board:

- It sends the scene that was tapped. Do not add schedules, rules or anything
  else that picks a scene (section 3).
- The brightness slider raises or lowers what the current scene gives each
  lamp. It sends brightness and nothing else, and it picks nothing. Its level
  is kept in memory only, so a board that has just started is at the middle:
  every scene as written.
- Keep its checks on who is asking: the Host check, the Origin check and the
  header a change must carry. Do not loosen them.
- It reports "sent to Govee", never "done" (section 5).
- An animated scene always has a run time.
- Tailscale's settings are Raymond's. Give him the command and he runs it. Do
  not run `tailscale serve` yourself, and never turn on Tailscale Funnel,
  which would put the board on the public internet.
- Starting at sign-in is Raymond's to switch on and off (2026-12-06):
  `autostart-on.bat` adds one shortcut to his Startup folder and
  `autostart-off.bat` removes it. Do not run either, and do not add any other
  way for the board to start by itself, such as a scheduled task, a service or
  a registry entry.
- Starting the board sends nothing to the lamps. Keep it so.
- The board that starts at sign-in runs whatever this folder holds. End a
  session with the folder on `main` and level with `origin/main`, or tell
  Raymond that it is not.
- What the board does not do yet waits for a row in `docs/wants.md` and
  Raymond's word.

## 5. Working with the lamps

- This machine runs Windows 11 with PowerShell.
- The tool has its own Python environment, `.venv` in this folder, and uses
  nothing from another project. Run it as `.\scenes ...` (that is
  `govee_scenes.py`) or `.venv\Scripts\python.exe ...`. Never use `py`,
  `python` or `pip` on their own: in a session they can pick another project's
  environment, which is what hardware check 6 found.
- The lamps take commands over Govee's cloud API only, and each lamp shows one
  colour at a time. `README.md` and `docs/hardware-check-*.md` hold what has
  been tested.
- Govee accepting a command does not show that a lamp changed. After any
  command that changes the lights, ask Raymond what he saw.
- Use `--dry-run` for anything that does not need the lamps.
  `.venv\Scripts\python.exe scene_board.py --check` loads the board without
  listening or sending, and prints which Python it ran on.
- `.venv\Scripts\python.exe tests\check_board.py` runs the board's checks
  against a mock of Govee on this machine. It sends nothing to Govee or the
  lamps and does not read the key. Run it before publishing a change to the
  board or the engine, and say how many checks passed.
- Write a new hardware check to `docs/hardware-check-N-YYYY-MM-DD.md`, without
  the key.
