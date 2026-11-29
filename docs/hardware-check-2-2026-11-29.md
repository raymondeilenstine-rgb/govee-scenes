# Hardware check 2, 29 November 2026

Second run against the real lamps, after [the first check](hardware-check-2026-11-29.md). This one tested floor_lamp (H6073, back left) and lamp_left (H6052, front left). `govee_scenes.py` was not changed. The temporary `check2_*` scenes were added to `scenes.yaml` for the check and removed afterwards, so `scenes.yaml` is unchanged.

## Answers

**(a) Can Govee's built-in and DIY scenes be started by name?**
- **Built-in: yes.** `{scene: "Fire"}` started Govee's Fire effect on both lamps.
- **DIY: not through the API.** Govee's API listed no DIY scenes for either lamp. The Govee Home app nevertheless had at least one DIY scene for the floor lamp, which was used in case 6c below. A `diy:` setting can't name a scene the API doesn't list.

**(b) Does a plain colour take afterwards, or does the lamp stay stuck?**
- **Colour took every time.** Applying teal brought the lamp back to solid teal after a built-in scene started by the script, and after music mode, a scene and a DIY scene each set in the app. No case got stuck, so no recovery steps were needed.

The first check found colour commands ignored until a colour was set once in the app. None of the modes tried here reproduced that, so its cause is still unknown.

## Scenes listed by `builtin`

| Lamp | Built-in scenes | DIY scenes |
|---|---|---|
| floor_lamp (H6073) | 32 | 0 |
| lamp_left (H6052) | 43 | 0 |

The two models offer different lists, so a `scene:` name has to come from that lamp's own list. The script matches names regardless of capitalisation. Fire, Aurora, Forest, Heartbeat, Leisure, Morning, Rainbow, Sunset Glow and Sweet appear on both.

First 20 names, as `builtin` lists them:

| # | floor_lamp | lamp_left |
|---|---|---|
| 1 | Afternoon | Aurora |
| 2 | Aurora | Breathe |
| 3 | Birthday | Cheerful |
| 4 | Candy | Cherry Blossom Festival |
| 5 | Cherry blossoms | Dancing |
| 6 | Christmas | Dark Clouds |
| 7 | Desert | Dense fog |
| 8 | Enthusiastic | Dreamland |
| 9 | Excited | Eating Dots |
| 10 | Father's Day | Falling Petals |
| 11 | Fire | Feather |
| 12 | Forest | Fire |
| 13 | Glacier | Firefly |
| 14 | Halloween | Fish tank |
| 15 | Heartbeat | Flower Field |
| 16 | Leisure | Flowing Light |
| 17 | Longing | Forest |
| 18 | Moonlight | Geometry |
| 19 | Morning | Goldfish |
| 20 | Mother's Day | Gradient |

## Cases

Every case started from the solid-teal baseline (`check2_colour`: `#00C8B4` at 50% on both lamps), which was confirmed on both lamps first. All commands went through the cloud.

| Step | Case | Lamps | What was seen |
|---|---|---|---|
| 4 | Built-in scene "Fire" applied by the script | floor_lamp, lamp_left | Both started Fire |
| 4 | Teal applied after Fire | floor_lamp, lamp_left | Both returned to solid teal |
| 5 | DIY round trip | — | Skipped: the API listed no DIY scenes |
| 6a | Teal applied while in music mode (set in app) | floor_lamp | First try inconclusive: no sound was playing, so the lamp never visibly left teal. Repeated with the lamp visibly reacting to sound: teal took and the music response stopped |
| 6b | Teal applied while running the app scene "Sun" | floor_lamp | Returned to solid teal |
| 6c | Teal applied while running a DIY scene chosen in the app | floor_lamp | Returned to solid teal. The DIY scene's name was not recorded |
| 7 | Recovery from a stuck state | — | Not needed: no case got stuck. `check2_white` was defined for this but never applied |
| 8 | Gradient switch plus `test-segments` | — | Skipped by choice |

## status output

Run at the end of the check, after the temporary scenes were removed.

```
Config: C:\Users\rjeil\Documents\GitHub\govee-scenes\scenes.yaml
API key: found   transport: auto
  lamp_left    H6052  24:85:86:0D:F5:DB:D2:B0    no segments known    cloud
  lamp_right   H6052  28:A1:0C:D7:0B:DD:94:C7    no segments known    cloud
  floor_lamp   H6073  54:3A:CA:34:38:39:73:38    no segments known    cloud
Cloud requests in the current 24h window: 222 of 9000 budgeted (Govee's cap is 10000).
```

## Still open

- **Check 1's stuck colour.** Music mode, an app scene and an app DIY scene didn't block colour here. If it happens again, note what the lamp was doing in the app before setting a colour there.
- **DIY scenes missing from the API.** The app had a DIY scene for the floor lamp that `builtin` didn't list. It's worth checking whether that depends on how the scene was created.
- **lamp_right** wasn't part of this check. It's the same model as lamp_left, so it is expected to behave the same.
- **Segments and the Gradient switch** (step 8) were not tested.
