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

- A scene board, web page, server or background service for this tool is on
  hold. Do not build one.
- The hold is reconsidered when `docs/wants.md` holds a want that the Govee
  app's Tap-to-Run does not meet. Raymond decides whether it lifts.
- If a board is ever built, four things must hold:
  1. It lives and runs in this repository.
  2. It listens on the tailnet and localhost only: never `0.0.0.0`, and never
     the home network's address.
  3. It reads and holds nothing of the agent system's.
  4. Nothing of the agent system calls it.

## 5. Working with the lamps

- This machine runs Windows 11 with PowerShell. Python is `py`.
- The lamps take commands over Govee's cloud API only, and each lamp shows one
  colour at a time. `README.md` and `docs/hardware-check-*.md` hold what has
  been tested.
- Govee accepting a command does not show that a lamp changed. After any
  command that changes the lights, ask Raymond what he saw.
- Use `--dry-run` for anything that does not need the lamps.
- Write a new hardware check to `docs/hardware-check-N-YYYY-MM-DD.md`, without
  the key.
