# Hardware check 4, 29 November 2026

Tests whether a DIY scene can be started by name, on version 0.2.0. Tested lamps: floor_lamp (H6073, back left) and lamp_left (H6052, front left). `govee_scenes.py` and `README.md` were not changed. A temporary `check4_diy` scene was added to `scenes.yaml` for the check and removed afterwards, so `scenes.yaml` is unchanged.

## Result

**Yes, a DIY scene can be started by name.** `{diy: "New effect"}` started the DIY scene on both lamps, and it matched what the Govee Home app shows for it. Applying `sunset` afterwards returned both lamps to steady colours.

[Check 2](hardware-check-2-2026-11-29.md) couldn't test this, because Govee's API listed no DIY scenes at the time. [Check 3](hardware-check-3-2026-11-29.md) found "New effect" listed on all three lamps.

## DIY scenes listed by `builtin`

| Lamp | DIY scenes |
|---|---|
| floor_lamp | New effect |
| lamp_left | New effect |

`list` accepted `{diy: "New effect"}` for both lamps, with no "Names that will not work" section.

## "New effect" as described in the Govee Home app

- **Colours:** all colours
- **Movement:** has effects (moves)
- **Made for:** appears under all three lamps, so no single lamp

## Steps

All commands went through the cloud. lamp_right was not part of this check.

| Step | Applied | Front left (lamp_left) | Back-left floor lamp |
|---|---|---|---|
| 4 | `sunset` (baseline) | Steady amber | Steady violet |
| 5 | `check4_diy` (`{diy: "New effect"}`) | Started "New effect"; matched the app | Started "New effect"; matched the app |
| 6 | `sunset` | Back to steady amber | Back to steady violet |

The baseline was applied twice. The front-left lamp was accidentally changed by hand during the first run, so `sunset` was re-applied. The table shows the second run.

## status output

```
Config: C:\Users\rjeil\Documents\GitHub\govee-scenes\scenes.yaml
API key: found   transport: auto
  lamp_left    H6052  24:85:86:0D:F5:DB:D2:B0    segments off         cloud
  lamp_right   H6052  28:A1:0C:D7:0B:DD:94:C7    segments off         cloud
  floor_lamp   H6073  54:3A:CA:34:38:39:73:38    segments off         cloud
Cloud requests in the current 24h window: 308 of 9000 budgeted (Govee's cap is 10000).
```
