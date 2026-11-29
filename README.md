# Govee custom scenes

Define lighting scenes for your Govee lights in a YAML file and apply them from the command line. Set up for a bedroom with two H6052 table lamps and one H6073 floor lamp.

| File | Purpose |
|---|---|
| `govee_scenes.py` | The scene engine. One file, needs Python 3.9+ and PyYAML. |
| `scenes.yaml` | Your lights, a colour palette and 11 starter scenes. This is the file you edit. |

Keep both files in the same folder.

## Setup

1. **Install the one dependency.**
   ```
   pip install pyyaml
   ```
2. **Get an API key.** In the Govee Home app, open your profile's settings and choose *Apply for API Key*. Govee emails the key.
3. **Store the key** in a file named `.env` beside `scenes.yaml`:
   ```
   GOVEE_API_KEY=your-key-here
   ```
   An environment variable named `GOVEE_API_KEY` works too.
4. **Find your lights.** This fills the three placeholder IDs in `scenes.yaml`:
   ```
   python govee_scenes.py discover --write
   ```
5. **Check left and right.** The two H6052 lamps are assigned in arbitrary order. Blink one, and swap the two `device:` values in `scenes.yaml` if it is the wrong lamp:
   ```
   python govee_scenes.py identify lamp_left
   ```
6. **Apply a scene.**
   ```
   python govee_scenes.py apply sunset
   ```

On macOS and Linux the command is usually `python3` rather than `python`.

### Recommended: switch on LAN Control

In the Govee Home app, open each light's settings and turn on *LAN Control*. The option can take a few minutes to appear after a light is added. With it on, the script reaches that light over your home network: changes are near-instant and animated scenes fade smoothly without using any of the cloud request allowance. Your computer has to be on the same network as the lights.

## Commands

| Command | What it does |
|---|---|
| `discover [--write]` | Lists your lights with model, ID, segment count and LAN address. `--write` fills placeholder IDs in `scenes.yaml`. |
| `list [-v]` | Lists scenes. `-v` shows what each light does. |
| `apply SCENE` | Applies a scene. Animated scenes run until Ctrl+C. |
| `apply SCENE --minutes 90 --then wind_down` | Runs an animated scene for 90 minutes, then applies a static one. |
| `off [LIGHT ...]` | Turns off the named lights, or all of them. |
| `identify LIGHT` | Blinks one light twice. |
| `test-segments LIGHT` | Turns the light blue, then one segment at a time red, so you can see whether per-segment control works and how many segments exist. |
| `builtin LIGHT` | Lists Govee's built-in scenes and your DIY scenes for a light. |
| `status` | Shows each light's transport and today's cloud request count. |

Add `--dry-run` to any command to print what would be sent without sending it.

## Writing scenes

A scene names what each light should do. Lights a scene does not mention are left alone.

```yaml
scenes:
  sunset:
    description: Amber and rose lamps, floor lamp fading ember to violet
    brightness: 55                      # default for every light in the scene
    lights:
      lamp_left:  {color: amber}        # palette name
      lamp_right: {color: "#FF2D78"}    # hex, always quoted
      floor_lamp: {gradient: [ember, rose, violet]}
```

Each light takes one of these, plus an optional `brightness` from 1 to 100:

| Setting | Meaning |
|---|---|
| `color` | `"#RRGGBB"`, a palette name, or `[r, g, b]` |
| `kelvin` | White by colour temperature, such as `2700`. Clamped to what the lamp supports. |
| `gradient` | Colours blended along the light's segments. A light without segments shows the first colour. |
| `scene` | One of Govee's built-in scenes, by name. See `builtin`. |
| `diy` | One of your DIY scenes from the Govee app, by name. |
| `off: true` | Turns the light off. |

`all:` stands for every light not named explicitly. Hex colours must be in quotes, because YAML treats a bare `#` as the start of a comment.

### Animated scenes

Add an `animate` block. The lights it drives are every light not given a fixed look under `lights`, or the ones listed in `targets`.

```yaml
  aurora:
    brightness: 45
    animate:
      mode: cycle                 # every light glides round the palette
      palette: [seafoam, teal, azure, violet]
      period: 600                 # seconds for one full trip
      phase: spread               # lights evenly offset (default), or sync

  campfire:
    brightness: 35
    animate:
      mode: shuffle               # lights trade palette colours
      palette: [crimson, ember, amber, gold]
      hold: 45                    # seconds each colour stays
      fade: 6                     # crossfade seconds, LAN only
```

A scene can mix both: `tide` holds a gradient on the floor lamp while the two table lamps drift.

## Cloud and LAN

The script picks a route per light each time it runs (`transport: auto`).

| | Cloud API | LAN |
|---|---|---|
| Needs | API key, internet | LAN Control on, same network |
| Colour, white, brightness, power | Yes | Yes |
| Gradients across segments | Yes | No |
| Built-in and DIY scenes | Yes | No |
| Limits | 10,000 requests a day per key | None |
| Animation | One step every 20 s by default, visible steps | Two steps a second, smooth |

With `auto`, a light that answers on the local network uses LAN for everything LAN can do and the cloud only for gradients and built-in scenes. Set `transport: cloud` or `transport: lan` in `scenes.yaml` to force one.

### The request allowance

Applying a static scene costs three cloud requests per light (power, colour, brightness); a gradient uses up to six for its colour bands instead of one. Animating over the cloud costs one request per light per step: three lights at the default 20-second step is 540 an hour. The script counts requests in `.govee_budget.json` and stops an animation once `daily_request_budget` (9,000 by default) is reached, so everyday control keeps working. If Govee answers "too many requests", the script waits and retries.

## What has been tested

The script was tested against a mock of Govee's cloud API and LAN protocol built from Govee's published API reference: discovery, every starter scene, gradients, built-in and DIY scene lookup, both animation modes, rate-limit handling, and the cloud/LAN fallback. It has not yet been run against real lamps. Three things to check on yours:

- **Segments.** Whether the H6052 and H6073 accept per-segment colour is reported by `discover`, and other Govee models are known to report segments that do not respond. Run `test-segments` on any light that lists segments. If the count is wrong, add `segments: N` under that light in `scenes.yaml`; `segments: 0` turns gradients off for it.
- **White range.** `wind_down` asks for 2200K. If a lamp's range starts higher, the script uses the lowest value it supports and says so.
- **LAN.** Both models are on community lists of LAN-capable Govee lights, but neither is marked as tested there.

## Files the script creates

| File | Contents |
|---|---|
| `.govee_devices.json` | What `discover` learned: segment counts, white range, scene names, LAN addresses. Safe to delete. |
| `.govee_budget.json` | Today's cloud request count. Safe to delete. |
| `.env` | Your API key. You create this one. Keep it out of any shared folder or repository. |
