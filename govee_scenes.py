#!/usr/bin/env python3
"""
govee_scenes.py - custom scenes for Govee lights, defined in YAML.

    python govee_scenes.py discover --write         find your lights, fill in their IDs
    python govee_scenes.py list                     show the scenes in scenes.yaml
    python govee_scenes.py apply sunset             apply a scene
    python govee_scenes.py apply aurora --minutes 90 --then wind_down
    python govee_scenes.py off                      turn every configured light off
    python govee_scenes.py identify lamp_left       blink one light
    python govee_scenes.py test-segments floor_lamp check per-segment control
    python govee_scenes.py builtin floor_lamp       list the effects stored on a light
    python govee_scenes.py preview floor_lamp Fire  try one effect on one light
    python govee_scenes.py status                   transports and request budget

Add --dry-run to any command to print what would be sent without sending it.

scene_board.py, beside this file, serves the same scenes as a page of tiles.

Two transports, chosen per light and per command:

  cloud  Govee's HTTPS API. Needs GOVEE_API_KEY (environment variable, or a
         .env file beside scenes.yaml). Does everything - segments, built-in
         scenes, DIY scenes - but is rate limited.
  lan    Govee's local UDP API. No key, no rate limit, fast. Whole-light power,
         brightness, colour and white temperature only. Needs "LAN Control"
         switched on for each light in the Govee Home app.

Requires Python 3.9+ and PyYAML. README.md, under Setup, gives this tool its
own environment (.venv) holding both.
"""
from __future__ import annotations

import argparse
import colorsys
import difflib
import json
import os
import random
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is missing from the Python that is running this script:\n"
             f"  {sys.executable}\n"
             "This tool runs in its own environment, .venv. Set it up with the two commands\n"
             "under Setup in README.md, then use scenes.bat or start-board.bat.")

__version__ = "0.4.0"

RGB = Tuple[int, int, int]

# --------------------------------------------------------------------------
# Protocol constants
# --------------------------------------------------------------------------

# GOVEE_API_BASE and GOVEE_LAN_SCAN_ADDR exist so the script can be pointed at
# a local mock for testing. Leave them unset in normal use.
API_BASE = os.environ.get("GOVEE_API_BASE", "https://openapi.api.govee.com").rstrip("/")
API_PREFIX = "/router/api/v1"

LAN_SCAN_ADDR = os.environ.get("GOVEE_LAN_SCAN_ADDR", "239.255.255.250")
LAN_SCAN_PORT = 4001     # lights listen here for the multicast scan
LAN_LISTEN_PORT = 4002   # lights reply to this port on our side
LAN_CTRL_PORT = 4003     # lights accept commands here

CAP_ON_OFF = "devices.capabilities.on_off"
CAP_RANGE = "devices.capabilities.range"
CAP_COLOR = "devices.capabilities.color_setting"
CAP_SEGMENT = "devices.capabilities.segment_color_setting"

GOVEE_DAILY_CAP = 10_000  # requests per API key per 24 hours

# Effects stored on the lamp itself, started by name.
# scenes.yaml key -> (cache key, wording)
EFFECT_KINDS: Dict[str, Tuple[str, str]] = {
    "scene": ("scenes", "built-in scene"),
    "diy": ("diy", "DIY scene"),
    "snapshot": ("snapshots", "snapshot"),
}

CACHE_FILE = ".govee_devices.json"
BUDGET_FILE = ".govee_budget.json"


class ConfigError(Exception):
    """Something in scenes.yaml (or the command line) needs fixing."""


class GoveeError(Exception):
    """A light or Govee's service did not do what was asked."""


# --------------------------------------------------------------------------
# Colour maths
# --------------------------------------------------------------------------

def hexstr(rgb: RGB) -> str:
    return "#%02X%02X%02X" % rgb


def pack(rgb: RGB) -> int:
    """Govee's cloud API takes colour as one integer: R*65536 + G*256 + B."""
    return (rgb[0] << 16) | (rgb[1] << 8) | rgb[2]


def parse_color(value: Any, palette: Dict[str, RGB], where: str) -> RGB:
    if value is None:
        raise ConfigError(
            f'{where}: colour is empty. Hex colours must be quoted in YAML '
            f'("#FF8800"), otherwise "#" starts a comment.'
        )
    if isinstance(value, (list, tuple)):
        if len(value) == 3 and all(isinstance(c, int) and 0 <= c <= 255 for c in value):
            return (value[0], value[1], value[2])
        raise ConfigError(f"{where}: an RGB list needs three integers from 0 to 255, got {value!r}")
    if isinstance(value, str):
        text = value.strip()
        if text in palette:
            return palette[text]
        if re.fullmatch(r"#[0-9a-fA-F]{6}", text):
            return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
        hint = difflib.get_close_matches(text, list(palette), n=1)
        extra = f' Did you mean "{hint[0]}"?' if hint else ""
        raise ConfigError(f'{where}: "{text}" is neither a "#RRGGBB" colour nor a palette name.{extra}')
    raise ConfigError(f'{where}: expected "#RRGGBB", a palette name or [r, g, b], got {value!r}')


def mix(a: RGB, b: RGB, t: float) -> RGB:
    """Blend a -> b through HSV along the shorter hue arc.

    Blending in plain RGB passes through grey between opposing colours, which
    looks muddy on a lamp. Going around the colour wheel keeps it saturated.
    """
    t = min(max(t, 0.0), 1.0)
    ha, sa, va = colorsys.rgb_to_hsv(a[0] / 255, a[1] / 255, a[2] / 255)
    hb, sb, vb = colorsys.rgb_to_hsv(b[0] / 255, b[1] / 255, b[2] / 255)
    if sa < 0.05:   # a is near white/grey: it has no meaningful hue, borrow b's
        ha = hb
    if sb < 0.05:
        hb = ha
    dh = ((hb - ha + 0.5) % 1.0) - 0.5
    r, g, bl = colorsys.hsv_to_rgb((ha + dh * t) % 1.0, sa + (sb - sa) * t, va + (vb - va) * t)
    return (round(r * 255), round(g * 255), round(bl * 255))


def sample(stops: List[RGB], pos: float, wrap: bool) -> RGB:
    """Colour at position `pos` (0..1) along a list of stops.

    wrap=True treats the stops as a loop, so pos 1.0 is back at the first.
    """
    n = len(stops)
    if n == 1:
        return stops[0]
    if wrap:
        x = (pos % 1.0) * n
        i = int(x) % n
        return mix(stops[i], stops[(i + 1) % n], x - int(x))
    x = min(max(pos, 0.0), 1.0) * (n - 1)
    i = min(int(x), n - 2)
    return mix(stops[i], stops[i + 1], x - i)


# --------------------------------------------------------------------------
# Configuration model
# --------------------------------------------------------------------------

@dataclass
class Settings:
    transport: str = "auto"                # auto | cloud | lan
    daily_request_budget: int = 9000       # stop animating before Govee's 10,000/day cap
    cloud_min_interval: float = 0.5        # seconds between cloud commands to one light
    cloud_animation_interval: float = 20.0 # seconds between animation updates over cloud
    lan_animation_interval: float = 0.5    # the same, over LAN
    max_gradient_bands: int = 6            # cloud commands spent painting one gradient


@dataclass
class Light:
    alias: str
    sku: str
    device: str
    ip: Optional[str] = None       # optional fixed LAN address
    segments: int = 0              # 0 = no per-segment control known
    segments_pinned: bool = False  # True when set by hand in scenes.yaml
    kelvin_range: Tuple[int, int] = (2000, 9000)
    lan: bool = False              # resolved at run time

    @property
    def placeholder(self) -> bool:
        return "PASTE" in self.device.upper() or not self.device.strip()


@dataclass
class Spec:
    """What one light does in a scene."""
    off: bool = False
    color: Optional[RGB] = None
    kelvin: Optional[int] = None
    gradient: Optional[List[RGB]] = None
    scene: Optional[str] = None    # one of Govee's built-in scenes, by name
    diy: Optional[str] = None      # one of your DIY scenes from the app, by name
    snapshot: Optional[str] = None # one of your snapshots from the app, by name
    brightness: Optional[int] = None

    def describe(self) -> str:
        if self.off:
            return "off"
        if self.scene:
            what = f'Govee scene "{self.scene}"'
        elif self.diy:
            what = f'DIY scene "{self.diy}"'
        elif self.snapshot:
            what = f'snapshot "{self.snapshot}"'
        elif self.gradient:
            what = "gradient " + " > ".join(hexstr(c) for c in self.gradient)
        elif self.kelvin:
            what = f"white {self.kelvin}K"
        elif self.color:
            what = hexstr(self.color)
        else:
            what = "unchanged colour"
        return what + (f" at {self.brightness}%" if self.brightness is not None else "")


@dataclass
class Animation:
    mode: str                      # cycle | shuffle
    palette: List[RGB]
    period: float = 600.0          # cycle: seconds for one trip round the palette
    hold: float = 60.0             # shuffle: seconds each colour stays
    fade: float = 5.0              # shuffle: seconds of crossfade (LAN only)
    interval: Optional[float] = None   # seconds between cloud updates (cycle)
    phase: Any = "spread"          # spread | sync | {alias: 0..1}
    targets: Optional[List[str]] = None
    seed: Optional[int] = None


@dataclass
class Scene:
    name: str
    description: str = ""
    lights: Dict[str, Spec] = field(default_factory=dict)
    animate: Optional[Animation] = None
    brightness: Optional[int] = None


@dataclass
class Config:
    path: Path
    settings: Settings
    palette: Dict[str, RGB]
    lights: Dict[str, Light]
    scenes: Dict[str, Scene]

    @property
    def folder(self) -> Path:
        return self.path.parent

    def light(self, alias: str) -> Light:
        if alias not in self.lights:
            raise ConfigError(f'No light called "{alias}".{_suggest(alias, self.lights)} '
                              f'Configured lights: {", ".join(self.lights) or "none"}.')
        return self.lights[alias]

    def scene(self, name: str) -> Scene:
        if name not in self.scenes:
            raise ConfigError(f'No scene called "{name}".{_suggest(name, self.scenes)} '
                              f'Run "list" to see them all.')
        return self.scenes[name]


def _suggest(word: str, options: Any) -> str:
    hit = difflib.get_close_matches(word, list(options), n=1)
    return f' Did you mean "{hit[0]}"?' if hit else ""


def _brightness(value: Any, where: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
        raise ConfigError(f"{where}: brightness must be a whole number from 1 to 100, got {value!r}")
    return value


def _number(value: Any, where: str, low: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < low:
        raise ConfigError(f"{where}: expected a number of at least {low:g}, got {value!r}")
    return float(value)


SPEC_MODES = ("off", "color", "kelvin", "gradient", "scene", "diy", "snapshot")


def _parse_spec(raw: Any, palette: Dict[str, RGB], default_brightness: Optional[int], where: str) -> Spec:
    if not isinstance(raw, dict):
        raise ConfigError(f'{where}: expected settings such as {{color: "#FF8800"}}, got {raw!r}')
    unknown = set(raw) - set(SPEC_MODES) - {"brightness"}
    if unknown:
        raise ConfigError(f"{where}: unknown setting(s) {sorted(unknown)}. "
                          f"Use one of {list(SPEC_MODES)}, plus brightness.")
    chosen = [m for m in SPEC_MODES if m in raw and raw[m] is not False]
    if len(chosen) > 1:
        raise ConfigError(f"{where}: pick one of {chosen}, not several.")
    spec = Spec(brightness=_brightness(raw.get("brightness", default_brightness), where))
    if not chosen:
        if spec.brightness is None:
            raise ConfigError(f"{where}: nothing to do. Give it a colour, a mode or a brightness.")
        return spec
    mode = chosen[0]
    value = raw[mode]
    if mode == "off":
        if value is not True:
            raise ConfigError(f"{where}: write `off: true`.")
        return Spec(off=True)
    if mode == "color":
        spec.color = parse_color(value, palette, where)
    elif mode == "kelvin":
        if isinstance(value, bool) or not isinstance(value, int) or not 1000 <= value <= 10000:
            raise ConfigError(f"{where}: kelvin must be a whole number such as 2700, got {value!r}")
        spec.kelvin = value
    elif mode == "gradient":
        if not isinstance(value, list) or len(value) < 2:
            raise ConfigError(f"{where}: gradient needs a list of at least two colours.")
        spec.gradient = [parse_color(c, palette, f"{where} gradient") for c in value]
    else:  # scene | diy | snapshot
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{where}: {mode} needs the name as shown in the Govee app.")
        setattr(spec, mode, value.strip())
    return spec


def _parse_animation(raw: Any, palette: Dict[str, RGB], lights: Dict[str, Light], where: str) -> Animation:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: expected a block with mode and palette.")
    known = {"mode", "palette", "period", "hold", "fade", "interval", "phase", "targets", "seed"}
    unknown = set(raw) - known
    if unknown:
        raise ConfigError(f"{where}: unknown setting(s) {sorted(unknown)}. Known: {sorted(known)}.")
    mode = raw.get("mode", "cycle")
    if mode not in ("cycle", "shuffle"):
        raise ConfigError(f'{where}: mode must be "cycle" or "shuffle", got {mode!r}')
    colours = raw.get("palette")
    if not isinstance(colours, list) or len(colours) < 2:
        raise ConfigError(f"{where}: palette needs a list of at least two colours.")
    anim = Animation(mode=mode, palette=[parse_color(c, palette, f"{where} palette") for c in colours])
    if "period" in raw:
        anim.period = _number(raw["period"], f"{where} period", 10)
    if "hold" in raw:
        anim.hold = _number(raw["hold"], f"{where} hold", 5)
    if "fade" in raw:
        anim.fade = _number(raw["fade"], f"{where} fade", 0)
    anim.fade = min(anim.fade, anim.hold)
    if raw.get("interval") is not None:
        anim.interval = _number(raw["interval"], f"{where} interval", 1)
    if raw.get("seed") is not None:
        anim.seed = int(raw["seed"])
    targets = raw.get("targets")
    if targets is not None:
        if not isinstance(targets, list) or not targets:
            raise ConfigError(f"{where}: targets must be a list of light names.")
        for alias in targets:
            if alias not in lights:
                raise ConfigError(f'{where}: target "{alias}" is not a configured light.{_suggest(alias, lights)}')
        anim.targets = list(targets)
    phase = raw.get("phase", "spread")
    if isinstance(phase, dict):
        for alias, value in phase.items():
            if alias not in lights:
                raise ConfigError(f'{where}: phase names "{alias}", which is not a configured light.')
            _number(value, f"{where} phase {alias}", 0)
    elif phase not in ("spread", "sync"):
        raise ConfigError(f'{where}: phase must be "spread", "sync" or a map of light name to 0..1.')
    anim.phase = phase
    return anim


def _unquoted_hex_hint(text: str) -> str:
    """Point at a bare #RRGGBB, the usual reason a scenes file stops parsing."""
    for number, line in enumerate(text.splitlines(), 1):
        bare = re.sub(r"\"[^\"]*\"|'[^']*'", "", line)   # ignore anything already quoted
        hit = re.search(r"(?:^|[\s\[,:{])(#[0-9A-Fa-f]{6})\b", bare)
        if hit and not bare.lstrip().startswith("#"):
            return (f'Line {number} has an unquoted {hit.group(1)}: YAML reads "#" as the start of a '
                    f'comment, so write "{hit.group(1)}" in quotes.')
    return ""


def find_config(explicit: Optional[str]) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise ConfigError(f"Config file not found: {path}")
        return path.resolve()
    for folder in (Path.cwd(), Path(__file__).resolve().parent):
        candidate = folder / "scenes.yaml"
        if candidate.is_file():
            return candidate.resolve()
    raise ConfigError("scenes.yaml not found beside this script or in the current folder. "
                      "Use --config to point at it.")


def load_config(path: Path) -> Config:
    text = path.read_text(encoding="utf-8")
    try:
        raw = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name} is not valid YAML. {_unquoted_hex_hint(text) or exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name}: expected settings, palette, lights and scenes sections.")

    settings = Settings()
    for key, value in (raw.get("settings") or {}).items():
        if not hasattr(settings, key):
            raise ConfigError(f'settings: unknown option "{key}".{_suggest(key, vars(settings))}')
        setattr(settings, key, value)
    if settings.transport not in ("auto", "cloud", "lan"):
        raise ConfigError('settings: transport must be "auto", "cloud" or "lan".')
    settings.daily_request_budget = int(_number(settings.daily_request_budget, "settings daily_request_budget", 1))
    settings.cloud_min_interval = _number(settings.cloud_min_interval, "settings cloud_min_interval", 0)
    settings.cloud_animation_interval = _number(settings.cloud_animation_interval, "settings cloud_animation_interval", 1)
    settings.lan_animation_interval = _number(settings.lan_animation_interval, "settings lan_animation_interval", 0.2)
    settings.max_gradient_bands = int(_number(settings.max_gradient_bands, "settings max_gradient_bands", 2))

    palette: Dict[str, RGB] = {}
    for name, value in (raw.get("palette") or {}).items():
        palette[str(name)] = parse_color(value, {}, f"palette {name}")

    lights: Dict[str, Light] = {}
    for alias, body in (raw.get("lights") or {}).items():
        alias = str(alias)
        if alias == "all":
            raise ConfigError('lights: "all" is reserved (it means every light in a scene).')
        if not isinstance(body, dict) or not body.get("sku") or body.get("device") is None:
            raise ConfigError(f"lights {alias}: needs both sku and device.")
        light = Light(alias=alias, sku=str(body["sku"]).strip(), device=str(body["device"]).strip())
        if body.get("ip"):
            light.ip = str(body["ip"]).strip()
        if body.get("segments") is not None:
            light.segments = int(_number(body["segments"], f"lights {alias} segments", 0))
            light.segments_pinned = True
        lights[alias] = light
    if not lights:
        raise ConfigError("No lights configured. Run `discover` and fill in the lights section.")

    scenes: Dict[str, Scene] = {}
    for name, body in (raw.get("scenes") or {}).items():
        name = str(name)
        where = f"scene {name}"
        if not isinstance(body, dict):
            raise ConfigError(f"{where}: expected a block with lights and/or animate.")
        unknown = set(body) - {"description", "brightness", "lights", "animate"}
        if unknown:
            raise ConfigError(f"{where}: unknown setting(s) {sorted(unknown)}.")
        scene = Scene(name=name, description=str(body.get("description") or ""))
        scene.brightness = _brightness(body.get("brightness"), where)
        entries = body.get("lights") or {}
        if not isinstance(entries, dict):
            raise ConfigError(f"{where}: lights must map light names to settings.")
        for alias, spec_raw in entries.items():
            alias = str(alias)
            if alias != "all" and alias not in lights:
                raise ConfigError(f'{where}: "{alias}" is not a configured light.{_suggest(alias, lights)}')
            scene.lights[alias] = _parse_spec(spec_raw, palette, scene.brightness, f"{where}, {alias}")
        if "all" in scene.lights:   # expand to every light not named explicitly
            shared = scene.lights.pop("all")
            for alias in lights:
                scene.lights.setdefault(alias, shared)
        if body.get("animate") is not None:
            scene.animate = _parse_animation(body["animate"], palette, lights, f"{where} animate")
        if not scene.lights and not scene.animate:
            raise ConfigError(f"{where}: has neither lights nor animate.")
        scenes[name] = scene

    return Config(path=path, settings=settings, palette=palette, lights=lights, scenes=scenes)


def load_api_key(folder: Path) -> Optional[str]:
    key = os.environ.get("GOVEE_API_KEY", "").strip()
    if key:
        return key
    env = folder / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GOVEE_API_KEY") and "=" in line:
                return line.split("=", 1)[1].strip().strip("'\"") or None
    return None


# --------------------------------------------------------------------------
# Local files: device cache and request budget
# --------------------------------------------------------------------------

class Cache:
    """What `discover` learned about each device: segments, scene lists, IPs."""

    def __init__(self, path: Path):
        self.path = path
        self.data: Dict[str, Any] = {"devices": {}}
        self._lock = threading.Lock()
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("devices"), dict):
                    self.data = loaded
            except ValueError:
                pass

    def device(self, device_id: str) -> Dict[str, Any]:
        return self.data["devices"].setdefault(device_id.upper(), {})

    def known(self, device_id: str) -> bool:
        return device_id.upper() in self.data["devices"]

    def save(self) -> None:
        with self._lock:
            self.data["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")


class Budget:
    """Counts cloud requests against Govee's rolling 24-hour allowance."""

    WINDOW = 24 * 3600

    def __init__(self, path: Path, limit: int, persist: bool = True):
        self.path = path
        self.limit = limit
        self.persist = persist
        self.window_start = time.time()
        self.count = 0
        self.server_remaining: Optional[int] = None
        self.server_limit = GOVEE_DAILY_CAP
        self._lock = threading.Lock()
        if path.is_file():
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.window_start = float(saved["window_start"])
                self.count = int(saved["count"])
            except (ValueError, KeyError, TypeError):
                pass
        self._roll()

    def _roll(self) -> None:
        if time.time() - self.window_start >= self.WINDOW:
            self.window_start = time.time()
            self.count = 0

    def spend(self, headers: Any = None) -> None:
        with self._lock:
            self._spend(headers)

    def _spend(self, headers: Any) -> None:
        self._roll()
        self.count += 1
        if headers is not None:
            # Only trust the header when it clearly describes the daily quota
            # rather than a per-minute window.
            limit = str(headers.get("X-RateLimit-Limit") or "")
            reported = str(headers.get("X-RateLimit-Remaining") or "")
            if limit.isdigit() and reported.isdigit() and int(limit) >= 1000:
                self.server_limit = int(limit)
                self.server_remaining = int(reported)
        if self.persist:
            try:
                self.path.write_text(json.dumps({"window_start": self.window_start, "count": self.count}),
                                     encoding="utf-8")
            except OSError:
                pass

    @property
    def exhausted(self) -> bool:
        """True when Govee itself reports the daily quota as used up."""
        return self.server_remaining == 0

    def remaining(self) -> int:
        self._roll()
        left = self.limit - self.count
        if self.server_remaining is not None:
            # Govee's own count includes other integrations sharing this key.
            left = min(left, self.server_remaining - max(self.server_limit - self.limit, 0))
        return left


# --------------------------------------------------------------------------
# Transports
# --------------------------------------------------------------------------

class Cloud:
    """Govee's HTTPS API."""

    def __init__(self, api_key: str, budget: Budget, min_interval: float):
        self.api_key = api_key
        self.budget = budget
        self.min_interval = min_interval
        self._last: Dict[str, float] = {}
        self._turns: Dict[str, threading.Lock] = {}   # one command at a time per light
        self._turns_guard = threading.Lock()

    def _request(self, method: str, path: str, body: Optional[dict] = None) -> dict:
        url = API_BASE + API_PREFIX + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        for attempt in range(4):
            request = urllib.request.Request(url, data=data, method=method, headers={
                "Content-Type": "application/json",
                "Govee-API-Key": self.api_key,
            })
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    self.budget.spend(response.headers)
                    text = response.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as err:
                self.budget.spend(err.headers)
                text = err.read().decode("utf-8", "replace")
                if err.code == 429:
                    if "24 hours" in text or self.budget.exhausted:
                        raise GoveeError("Govee's daily limit of 10,000 requests for this API key is used up. "
                                         "It resets on a rolling 24-hour basis.") from None
                    wait = self._retry_after(err.headers, attempt)
                    if attempt == 3:
                        raise GoveeError("Govee keeps answering 'too many requests'. Wait a minute and retry.") from None
                    print(f"  (rate limited by Govee, waiting {wait:.0f}s)", flush=True)
                    time.sleep(wait)
                    continue
                if err.code in (401, 403):
                    raise GoveeError("Govee rejected the API key. Check GOVEE_API_KEY.") from None
                raise GoveeError(f"Govee answered HTTP {err.code}: {text[:200]}") from None
            except urllib.error.URLError as err:
                raise GoveeError(f"Could not reach Govee's API: {err.reason}") from None
            try:
                payload = json.loads(text or "{}")
            except ValueError:
                raise GoveeError(f"Govee sent something that is not JSON: {text[:120]}") from None
            code = payload.get("code", 200)
            if code != 200:
                message = payload.get("msg") or payload.get("message") or text[:200]
                raise GoveeError(f"Govee refused the request ({code}): {message}")
            return payload
        raise GoveeError("Request failed.")  # pragma: no cover

    @staticmethod
    def _retry_after(headers: Any, attempt: int) -> float:
        wait: Optional[float] = None
        value = headers.get("Retry-After")
        if value and str(value).strip().isdigit():
            wait = float(value)
        else:
            reset = headers.get("API-RateLimit-Reset")
            if reset and str(reset).strip().isdigit():
                wait = float(reset) - time.time()
        if wait is None or wait <= 0:
            wait = 10.0 * (attempt + 1)
        return min(max(wait, 1.0), 65.0)

    def devices(self) -> List[dict]:
        return self._request("GET", "/user/devices").get("data") or []

    def device_entry(self, device: str) -> Optional[dict]:
        """One device's entry from the account's device list, or None."""
        for dev in self.devices():
            if str(dev.get("device") or "").upper() == device.upper():
                return dev
        return None

    def control(self, sku: str, device: str, cap_type: str, instance: str, value: Any) -> dict:
        # Two threads can address one light: an animation stepping its colour
        # while the scene board changes its brightness. Each light takes its
        # commands one at a time, spaced by min_interval, whoever sends them.
        with self._turns_guard:
            turn = self._turns.setdefault(device, threading.Lock())
        with turn:
            last = self._last.get(device)
            if last is not None:
                gap = self.min_interval - (time.monotonic() - last)
                if gap > 0:
                    time.sleep(gap)
            body = {"requestId": str(uuid.uuid4()),
                    "payload": {"sku": sku, "device": device,
                                "capability": {"type": cap_type, "instance": instance, "value": value}}}
            try:
                return self._request("POST", "/device/control", body)
            finally:
                self._last[device] = time.monotonic()

    def scene_options(self, sku: str, device: str, diy: bool) -> List[dict]:
        """Capabilities listing the built-in (or DIY) scenes for one device."""
        body = {"requestId": str(uuid.uuid4()), "payload": {"sku": sku, "device": device}}
        reply = self._request("POST", "/device/diy-scenes" if diy else "/device/scenes", body)
        return (reply.get("payload") or {}).get("capabilities") or []


class Lan:
    """Govee's local UDP API."""

    def __init__(self) -> None:
        self.sock: Optional[socket.socket] = None
        self.error = ""
        self._last: Dict[str, float] = {}

    def open(self) -> bool:
        if self.sock is not None:
            return True
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", LAN_LISTEN_PORT))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        except OSError as err:
            self.error = (f"could not open UDP port {LAN_LISTEN_PORT} ({err}). Another Govee integration on "
                          f"this computer (Home Assistant, Homebridge, govee2mqtt) may be holding it")
            return False
        self.sock = sock
        return True

    def close(self) -> None:
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def _replies(self, timeout: float) -> Iterator[Tuple[dict, str]]:
        assert self.sock is not None
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            self.sock.settimeout(left)
            try:
                data, addr = self.sock.recvfrom(4096)
            except OSError:      # includes socket.timeout
                return
            try:
                message = json.loads(data.decode("utf-8", "replace")).get("msg") or {}
            except (ValueError, AttributeError):
                continue
            if isinstance(message, dict):
                yield message, addr[0]

    def scan(self, wanted: Optional[set] = None, timeout: float = 1.2) -> Dict[str, Dict[str, str]]:
        """Ask every LAN-enabled light to announce itself. Returns id -> {ip, sku}."""
        assert self.sock is not None
        found: Dict[str, Dict[str, str]] = {}
        packet = json.dumps({"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}).encode()
        try:
            self.sock.sendto(packet, (LAN_SCAN_ADDR, LAN_SCAN_PORT))
        except OSError:
            return found
        for message, sender in self._replies(timeout):
            if message.get("cmd") != "scan":
                continue
            data = message.get("data") or {}
            device = str(data.get("device") or "").upper()
            if device:
                found[device] = {"ip": str(data.get("ip") or sender), "sku": str(data.get("sku") or "")}
            if wanted and wanted <= set(found):
                break
        return found

    def probe(self, ip: str, timeout: float = 0.7) -> bool:
        """True if the light at `ip` answers a status request."""
        self.send(ip, "devStatus", {})
        for message, sender in self._replies(timeout):
            if message.get("cmd") == "devStatus" and sender == ip:
                return True
        return False

    def send(self, ip: str, cmd: str, data: dict) -> None:
        assert self.sock is not None
        last = self._last.get(ip)
        if last is not None:
            gap = 0.08 - (time.monotonic() - last)   # lights drop packets sent back to back
            if gap > 0:
                time.sleep(gap)
        try:
            self.sock.sendto(json.dumps({"msg": {"cmd": cmd, "data": data}}).encode(), (ip, LAN_CTRL_PORT))
        except OSError as err:
            raise GoveeError(f"Could not send to {ip} on the local network: {err}") from None
        self._last[ip] = time.monotonic()


# --------------------------------------------------------------------------
# Capability parsing
# --------------------------------------------------------------------------

def summarize_capabilities(capabilities: List[dict]) -> Dict[str, Any]:
    """Boil a device's capability list down to what the scene engine uses."""
    out: Dict[str, Any] = {"segments": 0, "kelvin": None, "instances": [], "scenes": {}, "snapshots": {}}
    for cap in capabilities or []:
        instance = cap.get("instance", "")
        params = cap.get("parameters") or {}
        out["instances"].append(instance)
        if instance == "segmentedColorRgb":
            for fld in params.get("fields") or []:
                bounds = fld.get("elementRange") or {}
                if fld.get("fieldName") == "segment" and "max" in bounds:
                    out["segments"] = int(bounds["max"]) + 1
        elif instance == "colorTemperatureK":
            bounds = params.get("range") or {}
            if "min" in bounds and "max" in bounds:
                out["kelvin"] = [int(bounds["min"]), int(bounds["max"])]
        elif instance == "lightScene":
            out["scenes"].update(scene_table([cap]))
        elif instance == "snapshot":
            out["snapshots"].update(scene_table([cap]))
    return out


def scene_table(capabilities: List[dict]) -> Dict[str, dict]:
    """name (lower case) -> what to send to activate it."""
    table: Dict[str, dict] = {}
    for cap in capabilities or []:
        for option in (cap.get("parameters") or {}).get("options") or []:
            name = str(option.get("name") or "").strip()
            if name and "value" in option:
                table[name.lower()] = {"name": name, "type": cap.get("type"),
                                       "instance": cap.get("instance"), "value": option["value"]}
    return table


def enrich_lights(cfg: Config, cache: Cache) -> None:
    """Fill in segment counts and kelvin ranges from the discover cache."""
    for light in cfg.lights.values():
        if not cache.known(light.device):
            continue
        info = cache.device(light.device)
        if not light.segments_pinned:
            light.segments = int(info.get("segments") or 0)
        if info.get("kelvin"):
            light.kelvin_range = (int(info["kelvin"][0]), int(info["kelvin"][1]))


# --------------------------------------------------------------------------
# The rig: lights plus whichever transport reaches each one
# --------------------------------------------------------------------------

class Rig:
    def __init__(self, cfg: Config, cache: Cache, dry_run: bool):
        self.cfg = cfg
        self.cache = cache
        self.dry_run = dry_run
        self.quiet = False
        self.lan = Lan()
        self.budget = Budget(cfg.folder / BUDGET_FILE, cfg.settings.daily_request_budget, persist=not dry_run)
        self._cloud: Optional[Cloud] = None
        self._noted: set = set()
        self._lock = threading.RLock()

    # -- plumbing ----------------------------------------------------------

    @property
    def cloud(self) -> Cloud:
        with self._lock:
            if self._cloud is None:
                key = load_api_key(self.cfg.folder)
                if not key:
                    raise ConfigError("This step needs Govee's cloud API, and no API key was found. Set the "
                                      "GOVEE_API_KEY environment variable or add GOVEE_API_KEY=... to a .env "
                                      "file beside scenes.yaml.")
                self._cloud = Cloud(key, self.budget, self.cfg.settings.cloud_min_interval)
            return self._cloud

    def note(self, text: str) -> None:
        with self._lock:
            if text not in self._noted:
                self._noted.add(text)
                print(f"  note: {text}")

    def together(self, jobs: List[Any]) -> None:
        """Run one job per light at the same time, so a scene lands all at once
        instead of lamp by lamp. Commands to any single light stay in order."""
        if self.dry_run or len(jobs) < 2:
            for job in jobs:
                job()
            return
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = [pool.submit(job) for job in jobs]
        for future in futures:
            future.result()   # re-raise the first failure, if any

    def _say(self, light: Light, text: str, via: str) -> None:
        if not self.quiet:
            tag = f"{via}, dry run" if self.dry_run else via
            with self._lock:   # lights run on separate threads; keep lines whole
                print(f"  {light.alias:<12} {text:<44} [{tag}]", flush=True)

    def _check(self, light: Light) -> None:
        if light.placeholder and not self.dry_run:
            raise ConfigError(f'Light "{light.alias}" still has a placeholder device ID. Run '
                              f"`discover --write` to fill in the real IDs in {self.cfg.path.name}.")

    def _send_cloud(self, light: Light, cap_type: str, instance: str, value: Any, text: str) -> None:
        self._check(light)
        if not self.dry_run:
            self.cloud.control(light.sku, light.device, cap_type, instance, value)
        self._say(light, text, "cloud")

    def _send_lan(self, light: Light, cmd: str, data: dict, text: str) -> None:
        if not self.dry_run:
            self.lan.send(light.ip or "", cmd, data)
        self._say(light, text, "lan")

    def resolve(self, lights: List[Light]) -> None:
        """Decide, per light, whether the local network can reach it."""
        mode = self.cfg.settings.transport
        for light in lights:
            light.lan = False
        if mode == "cloud":
            return
        if self.dry_run:
            for light in lights:
                light.lan = mode == "lan" or bool(light.ip)
            return
        if not self.lan.open():
            if mode == "lan":
                raise GoveeError(f"LAN control unavailable: {self.lan.error}.")
            self.note(f"local network control unavailable ({self.lan.error}); using the cloud API")
            return
        found = self.lan.scan(wanted={l.device.upper() for l in lights})
        for light in lights:
            hit = found.get(light.device.upper())
            if hit:
                light.ip, light.lan = hit["ip"], True
            elif light.ip and self.lan.probe(light.ip):
                light.lan = True
        if mode == "lan":
            missing = [l.alias for l in lights if not l.lan]
            if missing:
                raise GoveeError(f"transport is set to lan, but these lights did not answer on the local "
                                 f"network: {', '.join(missing)}. Switch on LAN Control for them in the "
                                 f"Govee Home app, or set transport: auto.")

    # -- what a light can be told to do -------------------------------------

    def power(self, light: Light, on: bool) -> None:
        text = "power on" if on else "power off"
        if light.lan:
            self._send_lan(light, "turn", {"value": int(on)}, text)
        else:
            self._send_cloud(light, CAP_ON_OFF, "powerSwitch", int(on), text)

    def brightness(self, light: Light, percent: int) -> None:
        text = f"brightness {percent}%"
        if light.lan:
            self._send_lan(light, "brightness", {"value": percent}, text)
        else:
            self._send_cloud(light, CAP_RANGE, "brightness", percent, text)

    def color(self, light: Light, rgb: RGB) -> None:
        text = f"colour {hexstr(rgb)}"
        if light.lan:
            self._send_lan(light, "colorwc",
                           {"color": {"r": rgb[0], "g": rgb[1], "b": rgb[2]}, "colorTemInKelvin": 0}, text)
        else:
            self._send_cloud(light, CAP_COLOR, "colorRgb", pack(rgb), text)

    def kelvin(self, light: Light, kelvin: int) -> None:
        low, high = light.kelvin_range
        clamped = min(max(kelvin, low), high)
        if clamped != kelvin:
            self.note(f"{light.alias} supports {low}-{high}K; using {clamped}K instead of {kelvin}K")
        text = f"white {clamped}K"
        if light.lan:
            self._send_lan(light, "colorwc",
                           {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": clamped}, text)
        else:
            self._send_cloud(light, CAP_COLOR, "colorTemperatureK", clamped, text)

    def segment(self, light: Light, indexes: List[int], rgb: RGB) -> None:
        span = str(indexes[0]) if len(indexes) == 1 else f"{indexes[0]}-{indexes[-1]}"
        self._send_cloud(light, CAP_SEGMENT, "segmentedColorRgb",
                         {"segment": indexes, "rgb": pack(rgb)}, f"segments {span} {hexstr(rgb)}")

    def gradient(self, light: Light, stops: List[RGB]) -> None:
        """Spread colours along the light's segments. Segments are cloud-only."""
        if light.segments < 2 or self.cfg.settings.transport == "lan":
            if self.cfg.settings.transport == "lan" and light.segments >= 2:
                why = "transport is lan, which cannot address segments"
            elif light.segments_pinned:
                why = "segments are switched off for it in scenes.yaml"
            else:
                why = "no per-segment control is known for it"
            self.note(f"{light.alias}: {why}, so the gradient becomes its first colour")
            self.color(light, stops[0])
            return
        bands = min(light.segments, self.cfg.settings.max_gradient_bands)
        for band in range(bands):
            first = band * light.segments // bands
            last = (band + 1) * light.segments // bands
            self.segment(light, list(range(first, last)), sample(stops, band / (bands - 1), wrap=False))

    def named_scene(self, light: Light, name: str, kind: str) -> None:
        """Start an effect stored on the lamp. kind is scene, diy or snapshot."""
        key, label = EFFECT_KINDS[kind]
        text = f'{label} "{name}"'
        if self.dry_run:
            self._say(light, text, "cloud")
            return
        self._check(light)
        stale = bool(self.cache.device(light.device).get(f"{key}_fetched"))
        table = self.effect_names(light, kind)
        entry = table.get(name.lower())
        if entry is None and stale:   # the cached list may predate one added in the app
            table = self.effect_names(light, kind, refresh=True)
            entry = table.get(name.lower())
        if entry is None:
            close = difflib.get_close_matches(name.lower(), list(table), n=3, cutoff=0.75)
            if close:
                hint = " Did you mean " + " or ".join(table[c]["name"] for c in close) + "?"
            elif not table:
                hint = f" Govee's API lists no {label}s for this lamp."
            else:
                hint = ""
            raise GoveeError(f'{light.alias} has no {label} called "{name}".{hint} '
                             f"Run `builtin {light.alias}` for the full list.")
        self.cloud.control(light.sku, light.device, entry["type"], entry["instance"], entry["value"])
        self._say(light, f'{label} "{entry["name"]}"', "cloud")

    def fetch_effects(self, light: Light, kind: str) -> List[dict]:
        """The raw capability entries Govee returns for one kind of effect."""
        if kind == "snapshot":   # snapshots are listed with the device itself
            entry = self.cloud.device_entry(light.device) or {}
            return [c for c in entry.get("capabilities") or [] if c.get("instance") == "snapshot"]
        return self.cloud.scene_options(light.sku, light.device, diy=(kind == "diy"))

    def effect_names(self, light: Light, kind: str, refresh: bool = False) -> Dict[str, dict]:
        """name (lower case) -> what to send, for one kind of effect on one lamp."""
        key, _label = EFFECT_KINDS[kind]
        with self._lock:
            info = self.cache.device(light.device)
        fetched_flag = f"{key}_fetched"
        if refresh or not info.get(fetched_flag):
            # Built-in scenes: keep any the device list already named.
            table = dict(info.get(key) or {}) if kind == "scene" else {}
            table.update(scene_table(self.fetch_effects(light, kind)))
            info[key] = table
            info[fetched_flag] = True
            self.cache.save()
        return info.get(key) or {}

    def apply_spec(self, light: Light, spec: Spec) -> None:
        if spec.off:
            self.power(light, False)
            return
        self.power(light, True)
        if spec.scene:
            self.named_scene(light, spec.scene, "scene")
        elif spec.diy:
            self.named_scene(light, spec.diy, "diy")
        elif spec.snapshot:
            self.named_scene(light, spec.snapshot, "snapshot")
        elif spec.gradient:
            self.gradient(light, spec.gradient)
        elif spec.kelvin:
            self.kelvin(light, spec.kelvin)
        elif spec.color:
            self.color(light, spec.color)
        if spec.brightness is not None:
            self.brightness(light, spec.brightness)


# --------------------------------------------------------------------------
# Animations: pure functions of time, sampled per light
# --------------------------------------------------------------------------

class Cycle:
    """Every light glides round the palette, each offset by its phase."""

    def __init__(self, anim: Animation, aliases: List[str]):
        self.palette, self.period = anim.palette, anim.period
        count = len(aliases)
        if anim.phase == "sync":
            self.phases = [0.0] * count
        elif isinstance(anim.phase, dict):
            self.phases = [float(anim.phase.get(a, 0.0)) for a in aliases]
        else:
            self.phases = [i / count for i in range(count)]

    def color_at(self, index: int, t: float) -> RGB:
        return sample(self.palette, t / self.period + self.phases[index], wrap=True)


class Shuffle:
    """Every `hold` seconds each light takes a different colour from the palette."""

    def __init__(self, anim: Animation, aliases: List[str]):
        self.palette, self.hold, self.fade = anim.palette, anim.hold, anim.fade
        self.count = len(aliases)
        self.seed = anim.seed if anim.seed is not None else random.randrange(1 << 30)
        self._rows: List[List[int]] = []

    def _row(self, k: int) -> List[int]:
        while len(self._rows) <= k:
            rng = random.Random(f"{self.seed}:{len(self._rows)}")
            order = list(range(len(self.palette)))
            rng.shuffle(order)
            previous = self._rows[-1] if self._rows else None
            row = [order[i % len(order)] for i in range(self.count)]
            for _ in range(len(order)):   # best effort: no light repeats its last colour
                if previous is None or all(row[i] != previous[i] for i in range(self.count)):
                    break
                order = order[1:] + order[:1]
                row = [order[i % len(order)] for i in range(self.count)]
            self._rows.append(row)
        return self._rows[k]

    def color_at(self, index: int, t: float) -> RGB:
        k = int(t // self.hold)
        into = t - k * self.hold
        current = self.palette[self._row(k)[index]]
        if self.fade > 0 and into > self.hold - self.fade:
            upcoming = self.palette[self._row(k + 1)[index]]
            return mix(current, upcoming, (into - (self.hold - self.fade)) / self.fade)
        return current


class _BudgetSpent(Exception):
    pass


def run_animation(rig: Rig, scene: Scene, targets: List[Light], minutes: Optional[float],
                  stop: Optional[threading.Event] = None) -> str:
    """Drive an animated scene until its time is up, the budget is spent or it
    is stopped. Returns the reason it ended.

    `stop` lets another thread end the animation (scene_board.py uses it). From
    the command line it is None and Ctrl+C ends the animation instead."""
    anim = scene.animate
    assert anim is not None
    aliases = [l.alias for l in targets]
    motion = Cycle(anim, aliases) if anim.mode == "cycle" else Shuffle(anim, aliases)
    settings = rig.cfg.settings

    def interval_for(light: Light) -> float:
        if light.lan:
            return settings.lan_animation_interval
        if anim.mode == "shuffle":
            return anim.hold    # cloud lights jump once per hold; no crossfade
        return max(anim.interval or settings.cloud_animation_interval, settings.cloud_min_interval)

    intervals = [interval_for(l) for l in targets]
    cloud_per_hour = sum(3600 / iv for l, iv in zip(targets, intervals) if not l.lan)
    over_cloud = [l.alias for l in targets if not l.lan]
    if over_cloud:
        left = rig.budget.remaining()
        hours = left / cloud_per_hour if cloud_per_hour else 0
        print(f"  {', '.join(over_cloud)} animate over the cloud API: about {cloud_per_hour:.0f} requests an "
              f"hour, so today's remaining budget ({max(left, 0)}) lasts roughly {hours:.1f} hours.")
        if settings.transport == "cloud":
            print("  Over the cloud each light steps to its next colour. It does not fade.")
        else:
            print("  Switch on LAN Control for those lights in the Govee Home app for smooth, unlimited fades.")
    if minutes:
        limit = f"for {minutes:g} minute(s)"
    else:
        limit = "until it is stopped" if stop is not None else "until you press Ctrl+C"
    print(f"  Animating {', '.join(aliases)} {limit}.")

    if rig.dry_run:
        print("  First minute, sampled every 20s:")
        for t in (0, 20, 40, 60):
            row = "  ".join(f"{a} {hexstr(motion.color_at(i, t))}" for i, a in enumerate(aliases))
            print(f"    t={t:>2}s  {row}")
        return "dry run"

    def wake(light: Light) -> None:
        rig.power(light, True)
        if scene.brightness is not None:
            rig.brightness(light, scene.brightness)

    rig.together([lambda l=light: wake(l) for light in targets])

    rig.quiet = True
    start = time.monotonic()
    due = [0.0] * len(targets)
    sent: List[Optional[RGB]] = [None] * len(targets)
    last_line = -1e9
    interactive = sys.stdout.isatty() and stop is None
    reason = "time is up"
    try:
        while True:
            if stop is not None and stop.is_set():
                reason = "stopped"
                break
            t = time.monotonic() - start
            if minutes and t >= minutes * 60:
                break
            for i, light in enumerate(targets):
                if t < due[i]:
                    continue
                due[i] = (int(t // intervals[i]) + 1) * intervals[i]
                rgb = motion.color_at(i, t)
                previous = sent[i]
                if rgb == previous:
                    continue
                if not light.lan and previous and max(abs(a - b) for a, b in zip(rgb, previous)) < 4:
                    continue   # not a visible change; keep the cloud request
                if not light.lan and rig.budget.remaining() <= 0:
                    reason = (f"today's cloud request budget ({settings.daily_request_budget}) is spent; "
                              f"raise daily_request_budget or enable LAN Control")
                    raise _BudgetSpent
                rig.color(light, rgb)
                sent[i] = rgb
            now = time.monotonic() - start
            if now - last_line >= (1.0 if interactive else 60.0):
                last_line = now
                colours = "  ".join(f"{a} {hexstr(c) if c else '-'}" for a, c in zip(aliases, sent))
                stamp = time.strftime("%H:%M:%S", time.gmtime(now))
                line = f"  {stamp}  {colours}  cloud requests today: {rig.budget.count}"
                print(("\r" + line + "   ") if interactive else line, end="" if interactive else "\n", flush=True)
            pause = max(0.02, min(min(due) - (time.monotonic() - start), 0.5))
            if stop is not None:
                stop.wait(pause)
            else:
                time.sleep(pause)
    except _BudgetSpent:
        pass
    except KeyboardInterrupt:
        reason = "stopped by you"
    finally:
        rig.quiet = False
        if interactive:
            print()
    print(f"  Animation ended: {reason}.")
    return reason


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def _setup(args: argparse.Namespace) -> Tuple[Config, Cache, Rig]:
    cfg = load_config(find_config(args.config))
    cache = Cache(cfg.folder / CACHE_FILE)
    enrich_lights(cfg, cache)
    return cfg, cache, Rig(cfg, cache, dry_run=args.dry_run)


def apply_scene(rig: Rig, scene: Scene, minutes: Optional[float] = None,
                stop: Optional[threading.Event] = None) -> Optional[str]:
    """Apply one scene. For an animated scene, returns why the animation ended."""
    cfg = rig.cfg
    static = [cfg.lights[a] for a in scene.lights]
    targets: List[Light] = []
    if scene.animate:
        names = scene.animate.targets or [a for a in cfg.lights if a not in scene.lights]
        targets = [cfg.lights[a] for a in names]
        if not targets:
            raise ConfigError(f"scene {scene.name}: animate has no lights left to drive. "
                              f"List them under animate.targets.")
    involved = list({l.alias: l for l in static + targets}.values())
    rig.resolve(involved)
    print(f'Scene "{scene.name}"' + (f" - {scene.description}" if scene.description else ""))
    rig.together([lambda l=light: rig.apply_spec(l, scene.lights[l.alias]) for light in static])
    if scene.animate:
        return run_animation(rig, scene, targets, minutes, stop)
    return None


def cmd_apply(args: argparse.Namespace) -> None:
    cfg, _cache, rig = _setup(args)
    scene = cfg.scene(args.scene)
    after = cfg.scene(args.then) if args.then else None
    if after is not None and after.animate:
        raise ConfigError("--then needs a scene without animation.")
    if (args.minutes or after) and not scene.animate:
        raise ConfigError(f'"{scene.name}" is not animated, so --minutes and --then do not apply.')
    try:
        apply_scene(rig, scene, args.minutes)
        if after is not None:
            apply_scene(rig, after)
    finally:
        rig.lan.close()


def effect_warnings(cfg: Config, cache: Cache) -> Tuple[List[str], List[str]]:
    """Compare scene, DIY and snapshot names with the lists `builtin` last saved.

    No network. Returns (warnings, lamps whose lists were never fetched)."""
    warnings: List[str] = []
    unchecked: List[str] = []
    for scene in cfg.scenes.values():
        for alias, spec in scene.lights.items():
            for kind, (key, label) in EFFECT_KINDS.items():
                name = getattr(spec, kind)
                if not name:
                    continue
                info = cache.data["devices"].get(cfg.lights[alias].device.upper()) or {}
                if not info.get(f"{key}_fetched"):
                    if alias not in unchecked:
                        unchecked.append(alias)
                    continue
                table = info.get(key) or {}
                if name.lower() in table:
                    continue
                close = difflib.get_close_matches(name.lower(), list(table), n=2, cutoff=0.75)
                hint = " Did you mean " + " or ".join(table[c]["name"] for c in close) + "?" if close else ""
                elsewhere = [a for a, other in cfg.lights.items() if a != alias and name.lower() in (
                    (cache.data["devices"].get(other.device.upper()) or {}).get(key) or {})]
                if elsewhere:
                    hint += f" ({', '.join(elsewhere)} has it; the two models have different lists.)"
                warnings.append(f'scene {scene.name}, {alias}: Govee lists no {label} called "{name}" '
                                f"for this lamp.{hint}")
    return warnings, unchecked


def cmd_list(args: argparse.Namespace) -> None:
    cfg = load_config(find_config(args.config))
    width = max(len(n) for n in cfg.scenes) if cfg.scenes else 0
    print(f"{len(cfg.scenes)} scene(s) in {cfg.path.name}:\n")
    for scene in cfg.scenes.values():
        if scene.animate:
            kind = f"animated ({scene.animate.mode})"
        elif any(spec.scene or spec.diy or spec.snapshot for spec in scene.lights.values()):
            kind = "lamp effects"
        else:
            kind = "colours"
        print(f"  {scene.name:<{width}}  {kind:<18} {scene.description}")
    if args.verbose:
        for scene in cfg.scenes.values():
            print(f"\n{scene.name}")
            for alias, spec in scene.lights.items():
                print(f"  {alias:<12} {spec.describe()}")
            if scene.animate:
                print(f"  animate      {scene.animate.mode} through "
                      f"{' '.join(hexstr(c) for c in scene.animate.palette)}")
    warnings, unchecked = effect_warnings(cfg, Cache(cfg.folder / CACHE_FILE))
    if warnings:
        print("\nNames that will not work:")
        for line in warnings:
            print(f"  {line}")
    if unchecked:
        print(f"\nEffect names not checked for: {', '.join(unchecked)}. "
              f"Run `builtin <light>` once for each to enable the check.")


def cmd_off(args: argparse.Namespace) -> None:
    cfg, _cache, rig = _setup(args)
    lights = [cfg.light(a) for a in args.lights] if args.lights else list(cfg.lights.values())
    try:
        rig.resolve(lights)
        rig.together([lambda l=light: rig.power(l, False) for light in lights])
    finally:
        rig.lan.close()


def cmd_identify(args: argparse.Namespace) -> None:
    cfg, _cache, rig = _setup(args)
    light = cfg.light(args.light)
    try:
        rig.resolve([light])
        print(f"Blinking {light.alias} twice; it ends up on.")
        for state in (False, True, False, True):
            rig.power(light, state)
            if not rig.dry_run:
                time.sleep(1.2)
    finally:
        rig.lan.close()


def cmd_test_segments(args: argparse.Namespace) -> None:
    cfg, _cache, rig = _setup(args)
    light = cfg.light(args.light)
    count = light.segments or 15
    if not light.segments:
        print(f"No segment count is known for {light.alias}; probing the API maximum of 15.")
    rig.cfg.settings.transport = "cloud"   # segments exist only in the cloud API
    rig.resolve([light])
    print(f"{light.alias}: turning the whole light blue, then one segment at a time red.\n"
          f"Watch where each new red section appears.\n")
    rig.power(light, True)
    rig.color(light, (0, 0, 255))
    for index in range(count):
        if not rig.dry_run:
            time.sleep(1.5)
        rig.segment(light, [index], (255, 0, 0))
    print(f"\nIf red stopped spreading before segment {count - 1}, the later segments do not exist on this\n"
          f"lamp: add `segments: N` (the number that lit) under {light.alias} in {cfg.path.name}.\n"
          f"If nothing turned red at all, this model ignores segment commands; add `segments: 0`.")


def cmd_builtin(args: argparse.Namespace) -> None:
    cfg, _cache, rig = _setup(args)
    light = cfg.light(args.light)
    if rig.dry_run:
        print("builtin reads from Govee's cloud API; nothing to show in a dry run.")
        return
    rig._check(light)
    for kind, title in (("scene", "Built-in scenes"), ("diy", "DIY scenes"), ("snapshot", "Snapshots")):
        if args.raw:
            print(f"\n{title} for {light.alias}, exactly as Govee's API returned them:")
            print(json.dumps(rig.fetch_effects(light, kind), indent=2))
            continue
        table = rig.effect_names(light, kind, refresh=True)
        print(f'\n{title} for {light.alias} ({len(table)}) - use as {{{kind}: "Name"}}:')
        names = sorted(entry["name"] for entry in table.values())
        if not names:
            print("  (Govee's API lists none for this lamp)")
        for i in range(0, len(names), 4):
            print("  " + "".join(f"{n:<26}" for n in names[i:i + 4]))


def cmd_preview(args: argparse.Namespace) -> None:
    """Start one named effect on one light, leaving the other lights alone."""
    cfg, _cache, rig = _setup(args)
    light = cfg.light(args.light)
    name = " ".join(args.name).strip()
    kinds = [args.kind] if args.kind else list(EFFECT_KINDS)
    if args.brightness is not None and not 1 <= args.brightness <= 100:
        raise ConfigError("--brightness must be from 1 to 100.")
    try:
        rig.resolve([light])
        if rig.dry_run:
            kind = kinds[0]
        else:
            rig._check(light)
            kind = next((k for k in kinds if name.lower() in rig.effect_names(light, k)), None)
            if kind is None:   # the saved lists may predate an effect added in the app
                kind = next((k for k in kinds if name.lower() in rig.effect_names(light, k, refresh=True)), None)
            if kind is None:
                known = {key: entry["name"] for k in kinds for key, entry in rig.effect_names(light, k).items()}
                close = difflib.get_close_matches(name.lower(), list(known), n=3, cutoff=0.75)
                hint = " Did you mean " + " or ".join(known[c] for c in close) + "?" if close else ""
                raise GoveeError(f'{light.alias} has no effect called "{name}".{hint} '
                                 f"Run `builtin {light.alias}` for the full list.")
        print(f"Preview on {light.alias} (other lights are left as they are)")
        rig.power(light, True)
        rig.named_scene(light, name, kind)
        if args.brightness is not None:
            rig.brightness(light, args.brightness)
    finally:
        rig.lan.close()


def cmd_status(args: argparse.Namespace) -> None:
    cfg, cache, rig = _setup(args)
    lights = list(cfg.lights.values())
    try:
        rig.resolve(lights)
    except GoveeError as err:
        print(f"warning: {err}\n")
    finally:
        rig.lan.close()
    print(f"Config: {cfg.path}")
    print(f"API key: {'found' if load_api_key(cfg.folder) else 'not found'}   "
          f"transport: {cfg.settings.transport}")
    for light in lights:
        via = f"LAN at {light.ip}" if light.lan else "cloud"
        if light.segments:
            seg = f"{light.segments} segments"
        else:
            seg = "segments off" if light.segments_pinned else "no segments known"
        ident = "PLACEHOLDER ID" if light.placeholder else light.device
        seen = "" if cache.known(light.device) or light.placeholder else "  (not in discover cache)"
        print(f"  {light.alias:<12} {light.sku:<6} {ident:<26} {seg:<20} {via}{seen}")
    budget = rig.budget
    print(f"Cloud requests in the current 24h window: {budget.count} of {budget.limit} budgeted "
          f"(Govee's cap is {GOVEE_DAILY_CAP}).")


def _slug(name: str, taken: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "light"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}_{n}", n + 1
    taken.add(slug)
    return slug


def cmd_discover(args: argparse.Namespace) -> None:
    path = find_config(args.config)
    folder = path.parent
    cache = Cache(folder / CACHE_FILE)
    configured: Dict[str, str] = {}             # device id -> light name
    placeholders: Dict[str, List[Light]] = {}   # model -> lights still waiting for an ID
    try:
        for light in load_config(path).lights.values():
            if light.placeholder:
                placeholders.setdefault(light.sku.upper(), []).append(light)
            else:
                configured[light.device.upper()] = light.alias
    except ConfigError as err:
        print(f"warning: {path.name} has a problem ({err}); listing devices anyway.\n")

    devices: Dict[str, Dict[str, Any]] = {}
    skipped: List[str] = []                     # account devices that are not lights
    key = load_api_key(folder)
    if key:
        budget = Budget(folder / BUDGET_FILE, Settings().daily_request_budget)
        for dev in Cloud(key, budget, 0.5).devices():
            device_id = str(dev.get("device") or "").upper()
            if not device_id:
                continue
            if dev.get("type") != "devices.types.light":
                # Other device kinds, and Govee Home app groups (which carry no type).
                skipped.append(str(dev.get("deviceName") or dev.get("sku") or device_id))
                continue
            summary = summarize_capabilities(dev.get("capabilities") or [])
            info = cache.device(device_id)
            info.update({"sku": dev.get("sku", ""), "name": dev.get("deviceName", ""),
                         "type": dev.get("type", ""), "segments": summary["segments"],
                         "kelvin": summary["kelvin"], "instances": summary["instances"],
                         "snapshots": summary["snapshots"], "snapshots_fetched": True})
            merged = dict(info.get("scenes") or {})
            merged.update(summary["scenes"])
            info["scenes"] = merged
            devices[device_id] = info
    else:
        print("No GOVEE_API_KEY found, so only lights with LAN Control switched on can be listed.\n")

    lan = Lan()
    if lan.open():
        for device_id, hit in lan.scan(timeout=3.0).items():
            info = cache.device(device_id)
            info["ip"] = hit["ip"]
            info.setdefault("sku", hit["sku"])
            info.setdefault("name", "")
            devices[device_id] = info
        lan.close()
    else:
        print(f"Local network scan skipped: {lan.error}.\n")
    cache.save()

    if not devices:
        print("No lights found. Check the API key, or switch on LAN Control in the Govee Home app.")
        return

    print(f"Found {len(devices)} light(s):\n")
    taken: set = set(configured.values()) | {l.alias for group in placeholders.values() for l in group}
    block = ["lights:"]
    fills: List[Tuple[Light, str]] = []         # placeholder light -> the ID found for it
    for device_id, info in devices.items():
        sku = str(info.get("sku") or "")
        waiting = placeholders.get(sku.upper()) or []
        if device_id in configured:
            alias, mark = configured[device_id], f"  -> configured as {configured[device_id]}"
        elif waiting:
            light = waiting.pop(0)
            fills.append((light, device_id))
            alias, mark = light.alias, f"  -> matches placeholder {light.alias}"
        else:
            alias, mark = _slug(info.get("name") or sku or "light", taken), ""
        name = info.get("name") or "(name unknown without the cloud API)"
        seg = f"{info['segments']} segments" if info.get("segments") else "no segments"
        net = f"LAN {info['ip']}" if info.get("ip") else "LAN Control off"
        print(f"  {name:<28} {sku:<6} {device_id:<24} {seg:<12} {net}{mark}")
        if device_id not in configured:
            block += [f"  {alias}:", f"    sku: {sku}", f'    device: "{device_id}"']

    if skipped:
        print(f"\n  (ignored, not lights - app groups and other devices: {', '.join(skipped)})")

    if args.write and fills:
        text = path.read_text(encoding="utf-8")
        done = []
        for light, device_id in fills:
            if text.count(light.device) == 1:   # only replace a placeholder that is unambiguous
                text = text.replace(light.device, device_id)
                done.append(f"{light.alias} = {device_id}")
        if done:
            path.write_text(text, encoding="utf-8")
            print(f"\nWrote {len(done)} device ID(s) into {path.name}: " + "; ".join(done))
        if len(done) < len(fills):
            print("Some placeholders were not unique in the file; paste those IDs by hand from the block below.")
    elif args.write:
        print("\nNothing to write: no placeholder lights in the config match a discovered device.")

    if len(block) == 1:
        print(f"\nEvery light found is already in {path.name}. Details saved to {CACHE_FILE}.")
        return
    if not (args.write and fills):
        print(f"\nPaste-ready block for {path.name} (or rerun with --write to fill placeholders in):\n")
        print("\n".join(block))
    print(f"\nDetails saved to {CACHE_FILE}. Two lamps of the same model are assigned in arbitrary order:\n"
          f"run `identify <name>` to see which is which, and swap their IDs if needed.")


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-c", "--config", help="path to scenes.yaml (default: beside this script)")
    common.add_argument("-n", "--dry-run", action="store_true", help="print what would be sent; send nothing")

    parser = argparse.ArgumentParser(prog="govee_scenes", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"govee_scenes {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    p = sub.add_parser("discover", parents=[common], help="find lights and print their IDs")
    p.add_argument("--write", action="store_true",
                   help="fill placeholder device IDs in scenes.yaml with the lights found")
    p.set_defaults(run=cmd_discover)

    p = sub.add_parser("list", parents=[common], help="list the scenes in scenes.yaml")
    p.add_argument("-v", "--verbose", action="store_true", help="show what each scene does per light")
    p.set_defaults(run=cmd_list)

    p = sub.add_parser("apply", parents=[common], help="apply a scene")
    p.add_argument("scene")
    p.add_argument("--minutes", type=float, help="stop an animated scene after this long")
    p.add_argument("--then", metavar="SCENE", help="scene to apply when an animated scene ends")
    p.set_defaults(run=cmd_apply)

    p = sub.add_parser("off", parents=[common], help="turn lights off (all, or the ones named)")
    p.add_argument("lights", nargs="*")
    p.set_defaults(run=cmd_off)

    p = sub.add_parser("identify", parents=[common], help="blink one light")
    p.add_argument("light")
    p.set_defaults(run=cmd_identify)

    p = sub.add_parser("test-segments", parents=[common], help="check per-segment control on one light")
    p.add_argument("light")
    p.set_defaults(run=cmd_test_segments)

    p = sub.add_parser("builtin", parents=[common],
                       help="list the built-in scenes, DIY scenes and snapshots Govee reports for a light")
    p.add_argument("light")
    p.add_argument("--raw", action="store_true",
                   help="print Govee's reply as JSON, to tell an empty list from a misread one")
    p.set_defaults(run=cmd_builtin)

    p = sub.add_parser("preview", parents=[common],
                       help="start one built-in scene, DIY scene or snapshot on one light, by name")
    p.add_argument("light")
    p.add_argument("name", nargs="+", help="the effect's name; quotes are optional")
    p.add_argument("--kind", choices=list(EFFECT_KINDS),
                   help="look only among built-in scenes, DIY scenes or snapshots")
    p.add_argument("--brightness", type=int, metavar="1-100")
    p.set_defaults(run=cmd_preview)

    p = sub.add_parser("status", parents=[common], help="show lights, transports and request budget")
    p.set_defaults(run=cmd_status)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except ConfigError as err:
        print(f"config error: {err}", file=sys.stderr)
        return 2
    except GoveeError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except BrokenPipeError:   # output was piped to something that stopped reading
        try:
            sys.stdout.close()
        except OSError:
            pass
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
