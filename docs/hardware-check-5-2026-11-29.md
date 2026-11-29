# Hardware check 5, 29 November 2026

Confirms version 0.2.1 on the real lamps: the new `preview` command, the new `new_effect` scene, and a moving floor-lamp effect for `stargazing`.

- **Version:** `govee_scenes 0.2.1`
- **Commit:** `8f05ab5` ("Update to 0.2.1: preview command and DIY scene")
- **Lamps:** lamp_left (H6052, front left), lamp_right (H6052, front right), floor_lamp (H6073, back left)

## Result

- `preview` changes only the named lamp.
- The DIY scene "New effect" now runs on all three lamps, including lamp_right, which check 4 didn't cover.
- The floor-lamp effect in `stargazing` is now **Night**, which pulses gently.
- Every command went through the cloud, with no errors or warnings.

## Steps

| Step | Command | What was seen |
|---|---|---|
| 4 | `preview floor_lamp Fire` | Only the floor lamp changed; it ran Fire |
| 5 | `preview lamp_right New effect` | Front-right lamp started the DIY scene "New effect", matching the app |
| 6 | `apply new_effect` | All three lamps ran "New effect" |
| 7 | `preview floor_lamp Star` | Floor lamp pulsed (see notes below) |
| 7 | `preview floor_lamp Night` | Couldn't judge: the table lamps were still running "New effect" and were distracting |
| 7 | `apply stargazing` (still using Star) | Applied to calm the table lamps: both went steady dim indigo; the floor lamp went back to Star |
| 7 | `preview floor_lamp Night` (again) | Floor lamp pulsed lightly, judged against dim indigo table lamps (see notes below) |
| 9 | `apply stargazing` (now using Night) | Table lamps steady dim indigo; floor lamp pulsing Night |
| 9 | `apply sunset` | All three back to steady colours: amber (front left), rose (front right), violet (floor lamp); the floor lamp stopped pulsing |

`preview` accepted the two-word name `New effect` without quotes.

## Floor-lamp effects tried for stargazing

| Effect | Moves? | Notes |
|---|---|---|
| Star | Yes, pulses | The pulsing is too strong for stargazing |
| Night | Yes, light pulsing | Liked for stargazing. **Chosen.** |
| Moonlight | — | Not tried; Night was chosen first |
| Glacier | — | Not tried; Night was chosen first |

[Check 3](hardware-check-3-2026-11-29.md) found that Universe, the original choice, looks still on this lamp.

## Change to scenes.yaml

`stargazing` now uses Night on the floor lamp. The description and comment were updated to match. Nothing else changed.

```diff
   stargazing:
-    description: Govee's Star effect on the floor lamp, table lamps in dim indigo
+    description: Govee's Night effect on the floor lamp, table lamps in dim indigo
     lights:
-      # "Universe" turned out to be a still indigo on this lamp. "Star" is a
-      # guess at one that moves: try others with `preview floor_lamp <name>`.
-      floor_lamp: {scene: "Star", brightness: 40}
+      # "Universe" is a still indigo on this lamp and "Star" pulses too strongly.
+      # "Night" pulses gently (hardware check 5).
+      floor_lamp: {scene: "Night", brightness: 40}
       lamp_left:  {color: indigo, brightness: 15}
       lamp_right: {color: indigo, brightness: 15}
```

## status output

```
Config: C:\Users\rjeil\Documents\GitHub\govee-scenes\scenes.yaml
API key: found   transport: auto
  lamp_left    H6052  24:85:86:0D:F5:DB:D2:B0    segments off         cloud
  lamp_right   H6052  28:A1:0C:D7:0B:DD:94:C7    segments off         cloud
  floor_lamp   H6073  54:3A:CA:34:38:39:73:38    segments off         cloud
Cloud requests in the current 24h window: 351 of 9000 budgeted (Govee's cap is 10000).
```
