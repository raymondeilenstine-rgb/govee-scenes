# Govee custom scenes

Define lighting scenes for Govee lights in a YAML file and apply them from the command line. Set up for a bedroom with two H6052 table lamps and one H6073 floor lamp.

| File | Purpose |
|---|---|
| `govee_scenes.py` | The scene engine (version 0.2.1). One file, needs Python 3.9+ and PyYAML. |
| `scenes.yaml` | The lights, a colour palette and 17 scenes. This is the file you edit. |
| `docs/` | Hardware check reports: what was tried on the real lamps and what happened. |

## What works on these lamps

Tested on the real lamps on 2026-11-29. The four reports in `docs/` have the detail.

| Capability | Result |
|---|---|
| Power, one colour per lamp, white temperature, brightness | Works on all three, over Govee's cloud API |
| Govee's built-in scenes, started by name | Works. The floor lamp lists 32 and the table lamps 43, and the two lists differ. |
| A plain colour after an effect, music mode or an app scene | Took every time in the second check |
| Your own DIY scenes from the Govee Home app, started by name | Works, once `builtin` lists the scene. "New effect" started on the floor lamp and a table lamp. |
| Colour per segment (gradients) | Does not work. The lamps report 15 segments, accept the command and ignore it. |
| LAN control | Not available. The Govee Home app does not offer the option for these lamps. |
| Snapshots by name | Supported by the script, not yet tried: no snapshots are saved on these lamps |

So a scene here gives each lamp one colour, one of Govee's built-in effects, or a DIY scene of your own. Several colours on a single lamp come only from the last two.

**Making your own multi-colour look:** design it in the Govee Home app's DIY editor and save it. Run `builtin <light>` to see whether Govee's API lists it yet, then use it in a scene as `{diy: "Its Name"}`. The API did not list a DIY scene in the second check and did in the third; what makes one appear is not known, so check with `builtin` before relying on a new one.

**If colours stop responding:** in the first check, colour commands were accepted but ignored until a colour was set once in the Govee Home app. The cause was never found and it did not happen again. If it does, set any colour in the app, re-apply the scene, and note what the lamp was doing beforehand.

## Setup

1. **Install Python and the one dependency.** On Windows the command is `py`; on macOS and Linux it is usually `python3`.
   ```
   py -m pip install -r requirements.txt
   ```
2. **Get an API key.** In the Govee Home app: profile tab, gear icon, *Apply for API Key*. Govee emails the key. One key per account: applying again cancels the old one.
3. **Store the key** in a file named `.env` beside `scenes.yaml`, as a single line:
   ```
   GOVEE_API_KEY=your-key-here
   ```
   `.env` is ignored by Git. Keep it that way.
4. **Find the lights.** For a fresh `scenes.yaml` with placeholder IDs:
   ```
   py govee_scenes.py discover --write
   ```
5. **Check left and right** with `py govee_scenes.py identify lamp_left`, and swap the two `device:` values if the wrong lamp blinks.
6. **Apply a scene.**
   ```
   py govee_scenes.py apply sunset
   ```

## Commands

| Command | What it does |
|---|---|
| `list [-v]` | Lists scenes, and warns about any effect name Govee does not list for that lamp. `-v` shows what each light does. |
| `apply SCENE` | Applies a scene. Animated scenes run until Ctrl+C. |
| `apply SCENE --minutes 90 --then wind_down` | Runs an animated scene for 90 minutes, then applies another scene. |
| `off [LIGHT ...]` | Turns off the named lights, or all of them. |
| `builtin LIGHT [--raw]` | Lists the built-in scenes, DIY scenes and snapshots Govee reports for a light. `--raw` prints Govee's reply as JSON. |
| `preview LIGHT NAME` | Starts one of those effects on one light, leaving the others alone. For trying effects before putting them in a scene. |
| `discover [--write]` | Lists the account's lights with model, ID and LAN address. `--write` fills placeholder IDs in `scenes.yaml`. App groups and other devices are ignored. |
| `identify LIGHT` | Blinks one light twice. |
| `test-segments LIGHT` | Turns the light blue, then one segment at a time red, to show whether per-segment control works. |
| `status` | Shows each light's transport and today's cloud request count. |

Add `--dry-run` to any command to print what would be sent without sending it.

Run `builtin` once for each light. It saves that lamp's list of effect names, which is what `list` checks scenes against.

## Writing scenes

A scene names what each light should do. Lights a scene does not mention are left alone.

```yaml
scenes:
  sunset:
    description: Amber and rose table lamps against a violet floor lamp
    brightness: 55                      # default for every light in the scene
    lights:
      lamp_left:  {color: amber}        # palette name
      lamp_right: {color: "#FF2D78"}    # hex, always quoted
      floor_lamp: {color: violet}

  stargazing:
    lights:
      floor_lamp: {scene: "Universe", brightness: 40}   # one of Govee's effects
      lamp_left:  {color: indigo, brightness: 15}
      lamp_right: {color: indigo, brightness: 15}
```

Each light takes one of these, plus an optional `brightness` from 1 to 100:

| Setting | Meaning |
|---|---|
| `color` | `"#RRGGBB"`, a palette name, or `[r, g, b]` |
| `kelvin` | White by colour temperature, such as `2700`. Both models accept 2000 to 9000. |
| `scene` | One of Govee's built-in scenes, by name. The name must be in that lamp's own list. |
| `diy` | A DIY scene you made in the Govee Home app, by name |
| `snapshot` | A snapshot saved in the Govee Home app, by name |
| `gradient` | Colours blended along a light's segments. A light without segments shows the first colour. |
| `off: true` | Turns the light off |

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
```

On these lamps an animated scene sends each lamp a new colour every 20 seconds over the cloud, and keeps running in the terminal until it is stopped. For continuous motion with nothing left running, use one of Govee's built-in scenes instead.

## The cloud request allowance

Govee allows 10,000 cloud requests per API key per day. Applying a scene costs three requests per light. An animated scene costs one request per light per step: three lights at the default 20-second step is 540 an hour. The script counts requests in `.govee_budget.json` and stops an animation once `daily_request_budget` (9,000 by default) is reached. If Govee answers "too many requests", the script waits and retries.

## Lights that do support LAN or segments

The script still handles both, for other Govee models:

- **LAN.** With `transport: auto`, a light that answers on the local network is driven there for power, colour, white and brightness, with no request limit and smooth fades. Turn on *LAN Control* in the light's settings in the Govee Home app.
- **Segments.** A light whose segments respond takes `gradient`. Run `test-segments` first. If the API reports segments that do not respond, set `segments: 0` under that light, as this file does for all three lamps.

## Files the script creates

| File | Contents |
|---|---|
| `.govee_devices.json` | What Govee reported for each lamp, including its effect names. Safe to delete. |
| `.govee_budget.json` | Today's cloud request count. Safe to delete. |
| `.env` | The API key. You create this one. Never commit it. |

## How it was tested

Each version is run against a mock of Govee's cloud API and LAN protocol that mirrors what the real account returned: the three lamps' capability lists, their real scene names, the DIY scene, and the account's app groups. All 17 scenes, discovery, effect listing, `preview`, name warnings, snapshots, both animation modes, rate-limit handling and the cloud and LAN fallback pass there.

On the real lamps, four checks ran on 2026-11-29: the first version twice, then 0.2.0 twice. What 0.2.1 adds (`preview`, the `new_effect` scene and the Star effect in `stargazing`) has not yet been run on them.
