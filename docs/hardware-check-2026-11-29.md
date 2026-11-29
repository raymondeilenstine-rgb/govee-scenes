# Hardware check, 29 November 2026

First run of `govee_scenes.py` against the real lamps: two H6052 table lamps and one H6073 floor lamp. `govee_scenes.py` was not changed. `scenes.yaml` was changed twice; see [Changes to scenes.yaml](#changes-to-scenesyaml).

## Summary

- All three lamps respond to power, whole-lamp colour, white temperature and brightness through Govee's cloud API.
- Per-segment colour does not work on any of them. Govee accepts the command and the lamp ignores it. Gradients are now turned off with `segments: 0`, so each gradient shows its first colour.
- LAN Control is off on all three lamps, so everything ran over the cloud.
- `sunset` and `wind_down` looked right on all three lamps. `aurora` ran over the cloud, which gives each lamp a colour update about every 20 seconds.
- Whole-lamp colour commands had no visible effect until a colour was set once in the Govee Home app. See [Colour commands were ignored at first](#colour-commands-were-ignored-at-first).

## Setup

- Windows 11, Python 3.12.10, PyYAML 6.0.3
- `transport: auto`. All three lamps resolved to cloud.
- Room layout, seen from where the check was run: table lamps front left and front right, floor lamp back left.

## Results per lamp

| | lamp_left | lamp_right | floor_lamp |
|---|---|---|---|
| Position | Front left | Front right | Back left |
| Model | H6052 | H6052 | H6073 |
| Segments reported by `discover` | 15 | 15 | 15 |
| Sections that lit in `test-segments` | 0. Whole lamp turned blue; no red appeared. | 0. Whole lamp turned blue; no red appeared. | 0. Whole lamp turned blue; no red appeared. |
| LAN or cloud | Cloud (LAN Control off) | Cloud (LAN Control off) | Cloud (LAN Control off) |
| `sunset` looked right | Yes (amber) | Yes (rose) | Yes (ember, the gradient's first colour) |
| `wind_down` looked right | Yes | Yes | Yes |
| `aurora` smooth or stepped | Appeared smooth; not watched closely | Appeared smooth; not watched closely | Appeared smooth; not watched closely |

`aurora` was run for one minute (`--minutes 1 --then wind_down`). It used 15 cloud requests: power and brightness for each lamp, then 3 colour updates per lamp, about 20 seconds apart. Over the cloud the script sends a colour step rather than a fade, so any smoothness comes from the lamp itself.

## Issues found

### Left and right were swapped

`discover --write` assigns the two H6052 lamps in arbitrary order. `identify lamp_left` blinked the front-right lamp, so the two `device:` values in `scenes.yaml` were swapped. Every test after the swap reached the expected lamp.

### Colour commands were ignored at first

Four watched `test-segments` runs (three on lamp_left, one on lamp_right) finished without errors, but the lamp did not change. A fifth run on lamp_right happened while nobody was watching. `identify`, which sends only power commands, blinked the front-right lamp normally both before and after these runs.

- **Not the lamps' connection.** With the phone's Bluetooth off, the Govee Home app could still change all three lamps' colour, so they were online through Govee's cloud.
- **Not the script hiding errors.** The script stops on any error Govee returns (`govee_scenes.py`, `Cloud._request`), so Govee accepted every command.
- **What fixed it:** setting a colour once in the Govee Home app. After that, whole-lamp colour worked on every run.

Probable cause: the lamps were in a scene, DIY or music mode that ignored colour sent through the developer API. Govee's developer forum has similar reports. Which mode the lamps were in was not checked.

If scenes stop changing colour, set a plain colour in the Govee Home app once, then re-apply the scene.

### Segment colour does nothing

On all three lamps, `segmentedColorRgb` commands were accepted and had no visible effect. Whole-lamp colour worked in the same run. `segments: 0` was added for all three lamps, as the script and README recommend for this case.

## Changes to scenes.yaml

1. Swapped the `device:` values of `lamp_left` and `lamp_right`.
2. Added `segments: 0` under `lamp_left`, `lamp_right` and `floor_lamp`.

## discover output

This ran before the left/right swap. The `lamp_left` and `lamp_right` assignments shown here are the ones that were later swapped.

```
Found 7 light(s):

  RGB LED Floor Lamp           H6073  54:3A:CA:34:38:39:73:38  15 segments  LAN Control off  -> matches placeholder floor_lamp
  Aura Table Lamp              H6052  28:A1:0C:D7:0B:DD:94:C7  15 segments  LAN Control off  -> matches placeholder lamp_left
  Aura Table Lamp1             H6052  24:85:86:0D:F5:DB:D2:B0  15 segments  LAN Control off  -> matches placeholder lamp_right
  Bedroom                      BaseGroup 6703158                  no segments  LAN Control off
  floor lamp                   SameModeGroup 6703164                  no segments  LAN Control off
  cylinder lights              SameModeGroup 6703154                  no segments  LAN Control off
  Family Room                  SameModeGroup 6613094                  no segments  LAN Control off

  (not lights, ignored: Smart Thermometer R1)

Wrote 3 device ID(s) into scenes.yaml: floor_lamp = 54:3A:CA:34:38:39:73:38; lamp_left = 28:A1:0C:D7:0B:DD:94:C7; lamp_right = 24:85:86:0D:F5:DB:D2:B0

Details saved to .govee_devices.json. Two lamps of the same model are assigned in arbitrary order:
run `identify <name>` to see which is which, and swap their IDs if needed.
```

The four group entries are Govee Home app groups, not lamps. No scene uses them.

## status output

Run at the end of the check, after both changes to `scenes.yaml`. "No segments known" reflects `segments: 0`.

```
Config: C:\Users\rjeil\Documents\GitHub\govee-scenes\scenes.yaml
API key: found   transport: auto
  lamp_left    H6052  24:85:86:0D:F5:DB:D2:B0    no segments known    cloud
  lamp_right   H6052  28:A1:0C:D7:0B:DD:94:C7    no segments known    cloud
  floor_lamp   H6073  54:3A:CA:34:38:39:73:38    no segments known    cloud
Cloud requests in the current 24h window: 178 of 9000 budgeted (Govee's cap is 10000).
```

## Not yet checked

- **LAN.** Turn on LAN Control for each lamp in the Govee Home app, re-run `discover`, then repeat the `aurora` run to see whether fades become smooth.
- **Segments and `gradientToggle`.** All three lamps list a `gradientToggle` capability, which the script never sends. Whether segment colour needs it switched on is untested.
- **White range.** Both models report 2000–9000K, so `wind_down`'s 2200K needed no adjustment.
- **Scenes not applied:** `ocean`, `forest`, `nebula`, `neon`, `embers`, `reading`, `campfire` and `tide`, and the `builtin` and `diy` settings.
