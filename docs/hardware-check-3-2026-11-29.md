# Hardware check 3, 29 November 2026

Confirms version 0.2.0 on the real lamps, after [check 1](hardware-check-2026-11-29.md) and [check 2](hardware-check-2-2026-11-29.md).

- **Version:** `govee_scenes 0.2.0`
- **Commit:** `40e33f1` ("Update to 0.2.0 after hardware checks")
- **Lamps:** lamp_left (H6052, front left), lamp_right (H6052, front right), floor_lamp (H6073, back left)

## Result

All four scenes worked on all three lamps, and every command went through the cloud. `discover` now lists only the three lamps. `list` reports no unusable effect names once `builtin` has been run for every lamp.

## discover output

```
Found 3 light(s):

  RGB LED Floor Lamp           H6073  54:3A:CA:34:38:39:73:38  15 segments  LAN Control off  -> configured as floor_lamp
  Aura Table Lamp              H6052  28:A1:0C:D7:0B:DD:94:C7  15 segments  LAN Control off  -> configured as lamp_right
  Aura Table Lamp1             H6052  24:85:86:0D:F5:DB:D2:B0  15 segments  LAN Control off  -> configured as lamp_left

  (ignored, not lights - app groups and other devices: Smart Thermometer R1, Bedroom, floor lamp, cylinder lights, Family Room)

Every light found is already in scenes.yaml. Details saved to .govee_devices.json.
```

## Scenes each lamp offers (`builtin`)

| Lamp | Built-in scenes | DIY scenes | Snapshots |
|---|---|---|---|
| floor_lamp | 32 | 1 ("New effect") | 0 |
| lamp_left | 43 | 1 ("New effect") | 0 |
| lamp_right | 43 | 1 ("New effect") | 0 |

**Snapshot names:** none. Govee's API lists no snapshots for any of the three lamps.

In check 2, the API listed no DIY scenes for floor_lamp or lamp_left. Each lamp now lists one, "New effect". This check did not confirm whether it's the DIY scene used in check 2's case 6c.

### Raw DIY and snapshot sections for floor_lamp (`builtin floor_lamp --raw`)

```
DIY scenes for floor_lamp, exactly as Govee's API returned them:
[
  {
    "type": "devices.capabilities.dynamic_scene",
    "instance": "diyScene",
    "parameters": {
      "dataType": "ENUM",
      "options": [
        {
          "name": "New effect",
          "value": 26693957
        }
      ]
    }
  }
]

Snapshots for floor_lamp, exactly as Govee's API returned them:
[
  {
    "type": "devices.capabilities.dynamic_scene",
    "instance": "snapshot",
    "parameters": {
      "dataType": "ENUM",
      "options": []
    }
  }
]
```

## Name check (`list`)

Before `builtin` had been run for lamp_right, `list` printed "Effect names not checked for: lamp_right". After `builtin` had been run for all three lamps, `list` showed 16 scenes, with no "Names that will not work" section and no "not checked" line.

## Scenes applied

| Scene | Sent | Front left (lamp_left) | Front right (lamp_right) | Back-left floor lamp |
|---|---|---|---|---|
| `fireside` | Fire on all three, 40% | Fire | Fire | Fire |
| `seaside` | Ocean on table lamps (45%); floor lamp azure `#1FA8FF` (30%) | Ocean | Ocean | Steady azure |
| `stargazing` | Universe on floor lamp (40%); table lamps indigo `#3A1FCC` (15%) | Steady dim indigo | Steady dim indigo | Changed from azure to a still indigo; no movement seen in 10–20 s |
| `sunset` | Table lamps amber `#FF9A1F` and rose `#FF2D78`; floor lamp violet `#7A3CFF`; all 55% | Amber | Rose | Violet |

Notes:
- **seaside:** at first, all three lamps were described as "ocean". A follow-up question confirmed that the floor lamp was a steady blue, which is what it was sent. The H6073 has no Ocean effect.
- **stargazing:** at first, the lamps were described the other way round (table lamps "Universe", floor lamp "solid indigo"). Follow-up questions confirmed the table lamps were a steady dim indigo, as sent. The floor lamp received only the Universe scene and brightness, and it changed colour, so the effect started. On the H6073, Universe looks static.

## status output

```
Config: C:\Users\rjeil\Documents\GitHub\govee-scenes\scenes.yaml
API key: found   transport: auto
  lamp_left    H6052  24:85:86:0D:F5:DB:D2:B0    segments off         cloud
  lamp_right   H6052  28:A1:0C:D7:0B:DD:94:C7    segments off         cloud
  floor_lamp   H6073  54:3A:CA:34:38:39:73:38    segments off         cloud
Cloud requests in the current 24h window: 271 of 9000 budgeted (Govee's cap is 10000).
```
