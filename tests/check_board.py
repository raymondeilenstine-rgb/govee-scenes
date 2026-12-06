#!/usr/bin/env python3
"""
check_board.py - checks for the scene board, run against mock_govee.py.

    .venv\\Scripts\\python.exe tests\\check_board.py         from the tool's folder, on Windows
    .venv/bin/python tests/check_board.py                  on macOS and Linux
    ... tests\\check_board.py -v                            also show what the board printed

It never talks to Govee and never touches the lamps, the key or the budget
count: it works in a temporary folder on scenes of its own, points the engine
at a mock on this computer, and gives it a made-up key. It stops before the
first check if the engine is not pointed at the mock. scenes.yaml is only read,
once, to see that it still loads.

Exit code 0 when every check passes, 1 otherwise. Needs PyYAML, as the tool does.
"""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from mock_govee import MockGovee  # noqa: E402

MOCK = MockGovee()
os.environ["GOVEE_API_BASE"] = MOCK.url
os.environ["GOVEE_API_KEY"] = "mock-key-not-a-real-one"
for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(name, None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

import govee_scenes as gs  # noqa: E402
import scene_board as sb   # noqa: E402

if gs.API_BASE != MOCK.url:
    sys.exit(f"Refusing to run: the engine is pointed at {gs.API_BASE}, not at the mock.")

DEVICES = {"lamp_left": "AA:00:00:00:00:00:00:01",
           "lamp_right": "AA:00:00:00:00:00:00:02",
           "floor_lamp": "AA:00:00:00:00:00:00:03"}
ALIAS = {device: alias for alias, device in DEVICES.items()}
TAILNET_NAME = "lamps.example.ts.net"

SCENES = """
settings:
  transport: cloud
  daily_request_budget: 9000
  cloud_min_interval: 0
  cloud_animation_interval: 1
board:
  port: {port}
  hosts: ["{host}"]
  brightness:
    levels: 9
    lowest: 0.3
    highest: 2.0
lights:
  lamp_left:  {{sku: H6052, device: "{lamp_left}", segments: 0}}
  lamp_right: {{sku: H6052, device: "{lamp_right}", segments: 0}}
  floor_lamp: {{sku: H6073, device: "{floor_lamp}", segments: 0}}
palette:
  amber: "#FF9A1F"
  rose: "#FF2D78"
  violet: "#7A3CFF"
  indigo: "#3A1FCC"
  azure: "#1FA8FF"
  teal: "#00C8B4"
scenes:
  sunset:
    description: One brightness for all three
    brightness: 55
    lights:
      lamp_left:  {{color: amber}}
      lamp_right: {{color: rose}}
      floor_lamp: {{color: violet}}
  reading:
    description: Bright table lamps, low floor lamp
    lights:
      lamp_left:  {{kelvin: 3000, brightness: 90}}
      lamp_right: {{kelvin: 3000, brightness: 90}}
      floor_lamp: {{color: amber, brightness: 30}}
  embers:
    description: Very dim
    lights:
      lamp_left:  {{color: rose, brightness: 15}}
      lamp_right: {{color: amber, brightness: 15}}
      floor_lamp: {{color: amber, brightness: 10}}
  stargazing:
    description: An effect on the floor lamp, dim colour on the others
    lights:
      floor_lamp: {{scene: "Night", brightness: 40}}
      lamp_left:  {{color: indigo, brightness: 15}}
      lamp_right: {{color: indigo, brightness: 15}}
  new_effect:
    description: A DIY scene with no brightness of its own
    lights:
      all: {{diy: "New effect"}}
  half:
    description: One lamp off, one lit, one not mentioned
    lights:
      lamp_left:  {{"off": true}}
      lamp_right: {{color: teal, brightness: 20}}
  aurora:
    description: All three move
    brightness: 45
    animate:
      mode: cycle
      palette: [teal, azure, violet]
      period: 600
  tide:
    description: Floor lamp still, table lamps move
    brightness: 50
    lights:
      floor_lamp: {{color: azure}}
    animate:
      mode: cycle
      palette: [teal, azure]
      period: 480
      phase: sync
"""

# What each scene's lamps are sent at levels -4 to +4 with lowest 0.3 and
# highest 2.0. Worked out by hand from  round(written x factor), 1 to 100,
# not by the code under test.
SUNSET = [17, 22, 30, 41, 55, 65, 78, 92, 100]
READING_TABLE = [27, 36, 49, 67, 90, 100, 100, 100, 100]
READING_FLOOR = [9, 12, 16, 22, 30, 36, 42, 50, 60]
EMBERS_TABLE = [5, 6, 8, 11, 15, 18, 21, 25, 30]
EMBERS_FLOOR = [3, 4, 5, 7, 10, 12, 14, 17, 20]
STAR_FLOOR = [12, 16, 22, 30, 40, 48, 57, 67, 80]
AURORA = [14, 18, 25, 33, 45, 54, 64, 76, 90]
TIDE = [15, 20, 27, 37, 50, 59, 71, 84, 100]


def at(row: List[int], level: int) -> int:
    return row[level + 4]


# --------------------------------------------------------------------------
# A very small test frame
# --------------------------------------------------------------------------

REAL_OUT = sys.stdout
PASSED: List[str] = []
FAILED: List[str] = []


def check(name: str, ok: Any, detail: Any = "") -> None:
    if ok:
        PASSED.append(name)
        print(f"  ok    {name}", file=REAL_OUT)
    else:
        FAILED.append(name)
        print(f"  FAIL  {name}" + (f"\n        {detail}" if detail != "" else ""), file=REAL_OUT)


def section(title: str) -> None:
    print(f"\n{title}", file=REAL_OUT)


def refuses(fn: Any, *args: Any) -> Optional[str]:
    """The ConfigError message fn raises, or None if it raises nothing."""
    try:
        fn(*args)
    except gs.ConfigError as err:
        return str(err)
    return None


# --------------------------------------------------------------------------
# Talking to the board as a browser would
# --------------------------------------------------------------------------

PORT = 0


def call(method: str, path: str, body: Any = None, headers: Optional[Dict[str, Optional[str]]] = None,
         raw: Optional[bytes] = None) -> Tuple[int, Any, Any]:
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=45)
    send: Dict[str, Optional[str]] = {"Host": f"127.0.0.1:{PORT}"}
    data = raw
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    if data is not None:
        send.update({"Content-Type": "application/json", "X-Scene-Board": "1"})
    send.update(headers or {})
    conn.request(method, path, body=data, headers={k: v for k, v in send.items() if v is not None})
    reply = conn.getresponse()
    content = reply.read()
    conn.close()
    try:
        return reply.status, json.loads(content), reply
    except ValueError:
        return reply.status, content, reply


def state() -> Dict[str, Any]:
    return call("GET", "/api/state")[1]


def apply(scene: str, minutes: Optional[int] = None) -> Tuple[int, Any]:
    body: Dict[str, Any] = {"scene": scene}
    if minutes is not None:
        body["minutes"] = minutes
    status, data, _ = call("POST", "/api/apply", body)
    return status, data


def slide(level: Any) -> Tuple[int, Any]:
    status, data, _ = call("POST", "/api/brightness", {"level": level})
    return status, data


def brightness(commands: List[Dict[str, Any]]) -> Dict[str, int]:
    return {ALIAS[c["device"]]: c["value"] for c in commands if c["instance"] == "brightness"}


def kinds(commands: List[Dict[str, Any]]) -> List[str]:
    return sorted({c["instance"] for c in commands})


def all_three(value: int) -> Dict[str, int]:
    return {alias: value for alias in DEVICES}


def table_and_floor(table: int, floor: int) -> Dict[str, int]:
    return {"lamp_left": table, "lamp_right": table, "floor_lamp": floor}


# --------------------------------------------------------------------------
# The checks
# --------------------------------------------------------------------------

def check_scale() -> None:
    section("The slider's scale")
    dimmer = sb.Dimmer(9, 0.3, 2.0)
    check("level 0 leaves every brightness from 1 to 100 as written",
          all(dimmer.at(b, 0) == b for b in range(1, 101)))
    check("the lowest and highest levels are the settings themselves",
          abs(dimmer.factor(-4) - 0.3) < 1e-9 and abs(dimmer.factor(4) - 2.0) < 1e-9)
    factors = [dimmer.factor(k) for k in range(-4, 5)]
    check("each level is brighter than the one below it", all(a < b for a, b in zip(factors, factors[1:])))
    down = [factors[i + 1] / factors[i] for i in range(0, 4)]
    up = [factors[i + 1] / factors[i] for i in range(4, 8)]
    check("going down, every step is the same share", max(down) - min(down) < 1e-9, down)
    check("going up, every step is the same share", max(up) - min(up) < 1e-9, up)
    check("nothing is ever sent below 1 or above 100",
          all(1 <= dimmer.at(b, k) <= 100 for b in range(1, 101) for k in range(-4, 5)))
    check("a brighter lamp never ends up dimmer than a dimmer one",
          all(dimmer.at(b, k) <= dimmer.at(b + 1, k) for b in range(1, 100) for k in range(-4, 5)))
    check("a lamp never gets dimmer as the slider goes up",
          all(dimmer.at(b, k) <= dimmer.at(b, k + 1) for b in range(1, 101) for k in range(-4, 4)))
    check("55 across the nine levels", [dimmer.at(55, k) for k in range(-4, 5)] == SUNSET,
          [dimmer.at(55, k) for k in range(-4, 5)])
    check("90 and 30 stay apart two levels down: 49 and 16", (dimmer.at(90, -2), dimmer.at(30, -2)) == (49, 16))
    check("a lamp with no brightness stays without one", dimmer.at(None, -3) is None)
    check("wording", [dimmer.label(k) for k in (-2, -1, 0, 1, 3)] ==
          ["2 levels dimmer", "1 level dimmer", "as written", "1 level brighter", "3 levels brighter"])
    check("a level must be a whole number in range",
          dimmer.holds(-4) and dimmer.holds(0) and dimmer.holds(4)
          and not any(dimmer.holds(v) for v in (5, -5, 1.0, "1", True, None)))
    odd = sb.Dimmer(5, 0.5, 1.5)
    check("five levels run from -2 to 2", odd.half == 2 and abs(odd.factor(-2) - 0.5) < 1e-9
          and abs(odd.factor(2) - 1.5) < 1e-9)


def check_settings() -> None:
    section("Settings under board: brightness:")
    check("no brightness section gives 9 levels, 0.3 to 2.0", sb.load_dimmer(None) == sb.Dimmer(9, 0.3, 2.0))
    check("levels, lowest and highest are read", sb.load_dimmer({"levels": 5, "lowest": 0.5, "highest": 1.5})
          == sb.Dimmer(5, 0.5, 1.5))
    check("one setting alone keeps the other defaults", sb.load_dimmer({"levels": 7}) == sb.Dimmer(7, 0.3, 2.0))
    for label, raw in [("an even number of levels", {"levels": 8}), ("one level", {"levels": 1}),
                       ("too many levels", {"levels": 23}), ("levels that is not whole", {"levels": 9.0}),
                       ("levels given as yes", {"levels": True}),
                       ("lowest of 1", {"lowest": 1}), ("lowest of 0", {"lowest": 0}),
                       ("highest of 1", {"highest": 1}), ("highest of 50", {"highest": 50}),
                       ("an unknown setting", {"steps": 4}), ("a bare number", 9)]:
        check(f"{label} is refused", refuses(sb.load_dimmer, raw) is not None)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "scenes.yaml"
        path.write_text("board:\n  port: 8377\n  address: 0.0.0.0\n", encoding="utf-8")
        message = refuses(sb.load_board_settings, path) or ""
        check("a setting for the listening address is still refused", "no setting for the address" in message, message)
    try:
        cfg = gs.load_config(ROOT / "scenes.yaml")
        port, hosts, dimmer = sb.load_board_settings(ROOT / "scenes.yaml")
        plans = [(scene.name, value, dimmer.at(value, level))
                 for scene in cfg.scenes.values() for _light, value in sb.brightness_plan(cfg, scene)
                 for level in range(-dimmer.half, dimmer.half + 1)]
        check("the real scenes.yaml loads, with its brightness settings",
              dimmer.levels % 2 == 1 and bool(plans) and all(1 <= sent <= 100 for _n, _v, sent in plans),
              f"{dimmer}")
    except gs.ConfigError as err:
        check("the real scenes.yaml loads, with its brightness settings", False, err)


def check_start(board: sb.Board) -> None:
    section("Starting the board")
    status, page, reply = call("GET", "/")
    check("the page is served, with the slider on it", status == 200 and b'id="dim-range"' in page)
    check("the page still carries its content security policy",
          "default-src 'self'" in (reply.getheader("Content-Security-Policy") or ""))
    status, script, _ = call("GET", "/board.js")
    check("the page's script knows the brightness address", status == 200 and b"/api/brightness" in script)
    status, scenes, _ = call("GET", "/api/scenes")
    span = scenes.get("brightness") or {}
    check("the scenes reply describes the slider",
          span.get("min") == -4 and span.get("max") == 4 and len(span.get("factors") or []) == 9
          and (span.get("labels") or [None] * 5)[4] == "as written", span)
    check("its middle factor is exactly 1", (span.get("factors") or [0] * 5)[4] == 1.0)
    now = state()
    check("a board that has just started is at level 0", now["brightness"] == {"level": 0, "label": "as written"})
    check("and knows of no current scene", now["current"] is None)
    check("starting the board and opening the page sent nothing to Govee",
          not MOCK.commands and not MOCK.lookups, (MOCK.commands, MOCK.lookups))


def check_still(board: sb.Board) -> None:
    section("The slider on a still scene")
    mark = MOCK.mark()
    status, data = apply("sunset")
    sent = MOCK.since(mark)
    check("at level 0 a scene is sent exactly as written",
          status == 200 and len(sent) == 9 and brightness(sent) == all_three(55)
          and kinds(sent) == ["brightness", "colorRgb", "powerSwitch"], sent)
    check("and its message is unchanged", data.get("text") == "Sunset sent to Govee", data.get("text"))
    now = state()
    check("the board remembers it as the current scene",
          now["current"]["scene"] == "sunset" and now["current"]["moving"] is False)

    mark = MOCK.mark()
    status, data = slide(-2)
    sent = MOCK.since(mark)
    check("moving the slider sends one brightness to each lamp and nothing else",
          status == 200 and len(sent) == 3 and kinds(sent) == ["brightness"], sent)
    check("two levels down, 55 becomes 30", brightness(sent) == all_three(at(SUNSET, -2)), brightness(sent))
    check("the reply says it was sent, not that it is done",
          data.get("text") == "Brightness (2 levels dimmer) sent to Govee", data.get("text"))
    now = state()
    check("the board holds the level", now["brightness"] == {"level": -2, "label": "2 levels dimmer"})
    check("the scene is still the current one, so its tile stays marked",
          now["current"]["scene"] == "sunset" and now["last"]["action"] == "brightness" and now["last"]["ok"])

    mark = MOCK.mark()
    status, data = slide(-2)
    check("asking for the level it is already at sends nothing",
          status == 200 and not MOCK.since(mark) and "already" in data.get("text", ""), data)

    mark = MOCK.mark()
    status, data = apply("reading")
    sent = MOCK.since(mark)
    check("the level carries to the next scene, and lamps set apart stay apart: 49, 49 and 16",
          status == 200 and brightness(sent) == table_and_floor(at(READING_TABLE, -2), at(READING_FLOOR, -2)),
          brightness(sent))
    check("the message says which level it went out at",
          data.get("text") == "Reading sent to Govee, 2 levels dimmer", data.get("text"))
    check("a dimmed scene still sends its colours and power as written",
          len(sent) == 9 and kinds(sent) == ["brightness", "colorRgb", "colorTemperatureK", "powerSwitch"], kinds(sent))

    for level in (-4, -1, 1, 4, 0):
        mark = MOCK.mark()
        status, _ = slide(level)
        sent = MOCK.since(mark)
        check(f"reading at level {level:+d}: {at(READING_TABLE, level)}, {at(READING_TABLE, level)} and "
              f"{at(READING_FLOOR, level)}",
              status == 200 and len(sent) == 3
              and brightness(sent) == table_and_floor(at(READING_TABLE, level), at(READING_FLOOR, level)),
              brightness(sent))
    check("back at the middle the numbers are the scene's own again", state()["brightness"]["level"] == 0)

    apply("embers")
    mark = MOCK.mark()
    slide(-4)
    check("the dimmest level on a very dim scene still sends at least 1: 5, 5 and 3",
          brightness(MOCK.since(mark)) == table_and_floor(at(EMBERS_TABLE, -4), at(EMBERS_FLOOR, -4)),
          brightness(MOCK.since(mark)))
    mark = MOCK.mark()
    slide(4)
    check("and the brightest: 30, 30 and 20",
          brightness(MOCK.since(mark)) == table_and_floor(at(EMBERS_TABLE, 4), at(EMBERS_FLOOR, 4)),
          brightness(MOCK.since(mark)))
    slide(0)


def check_effects(board: sb.Board) -> None:
    section("Effects, lamps that are off, and scenes with no brightness")
    apply("stargazing")
    mark = MOCK.mark()
    status, _ = slide(2)
    sent = MOCK.since(mark)
    check("an effect lamp is moved like any other: floor 57, table lamps 21",
          status == 200 and kinds(sent) == ["brightness"]
          and brightness(sent) == table_and_floor(at(EMBERS_TABLE, 2), at(STAR_FLOOR, 2)), brightness(sent))
    slide(0)

    mark = MOCK.mark()
    status, _ = apply("new_effect")
    sent = MOCK.since(mark)
    check("a scene with no brightness of its own sends none", status == 200 and "brightness" not in kinds(sent), sent)
    mark = MOCK.mark()
    status, data = slide(-1)
    check("the slider then sends nothing and says why",
          status == 200 and not MOCK.since(mark) and "no brightness to change" in data.get("text", ""), data)
    check("but it keeps the level for the next scene", state()["brightness"]["level"] == -1)
    mark = MOCK.mark()
    apply("sunset")
    check("which then goes out one level down: 41", brightness(MOCK.since(mark)) == all_three(at(SUNSET, -1)),
          brightness(MOCK.since(mark)))
    slide(0)

    apply("half")
    mark = MOCK.mark()
    status, _ = slide(3)
    sent = MOCK.since(mark)
    check("a lamp the scene turns off, and one it does not mention, are left alone",
          status == 200 and len(sent) == 1 and brightness(sent) == {"lamp_right": 34}, sent)
    slide(0)


def check_off(board: sb.Board) -> None:
    section("After Lights off")
    apply("sunset")
    status, _, _ = call("POST", "/api/off", {})
    check("Lights off clears the current scene", status == 200 and state()["current"] is None)
    mark = MOCK.mark()
    status, data = slide(-3)
    check("the slider then sends nothing, so it cannot turn a lamp back on",
          status == 200 and not MOCK.since(mark), MOCK.since(mark))
    check("it keeps the level and says so", state()["brightness"]["level"] == -3
          and data.get("text") == "Brightness (3 levels dimmer) kept for the next scene you tap", data)
    mark = MOCK.mark()
    apply("sunset")
    check("the next scene goes out at that level: 22", brightness(MOCK.since(mark)) == all_three(at(SUNSET, -3)),
          brightness(MOCK.since(mark)))
    slide(0)


def check_refusals(board: sb.Board) -> None:
    section("What the board refuses")
    apply("sunset")
    for label, level in [("a level above the top", 5), ("a level below the bottom", -5), ("half a level", 1.5),
                         ("a level in quotes", "2"), ("yes for a level", True), ("no level at all", None)]:
        mark = MOCK.mark()
        status, data = slide(level)
        check(f"{label} is refused and sends nothing",
              status == 400 and not MOCK.since(mark) and state()["brightness"]["level"] == 0, (status, data))

    mark = MOCK.mark()
    status, _, _ = call("POST", "/api/brightness", {"level": -1}, headers={"X-Scene-Board": None})
    check("a change without the board's header is refused", status == 403 and not MOCK.since(mark), status)
    status, _, _ = call("POST", "/api/brightness", {"level": -1}, headers={"Origin": "https://example.com"})
    check("a change from another site is refused", status == 403 and not MOCK.since(mark), status)
    status, _, _ = call("POST", "/api/brightness", {"level": -1}, headers={"Sec-Fetch-Site": "cross-site"})
    check("a cross-site request is refused", status == 403 and not MOCK.since(mark), status)
    status, _, _ = call("POST", "/api/brightness", {"level": -1}, headers={"Host": "evil.example.com"})
    check("a request addressed to another name is refused", status == 403 and not MOCK.since(mark), status)
    status, _, _ = call("POST", "/api/brightness", raw=b"level=-1", headers={"Content-Type": "text/plain"})
    check("a change that is not JSON is refused", status == 415 and not MOCK.since(mark), status)
    status, _, _ = call("GET", "/api/brightness")
    check("the brightness address answers changes only", status == 404, status)
    check("none of those moved the level", state()["brightness"]["level"] == 0)

    status, data, _ = call("POST", "/api/brightness", {"level": -1},
                           headers={"Host": TAILNET_NAME, "Origin": f"https://{TAILNET_NAME}"})
    check("the slider works under the tailnet name, as a phone sends it", status == 200, (status, data))
    slide(0)

    mark = MOCK.mark()
    MOCK.fail_next(1)
    status, data = slide(-2)
    now = state()
    check("when Govee refuses a brightness the board says it failed",
          status == 502 and data.get("text", "").startswith("Brightness failed") and now["last"]["ok"] is False, data)
    check("and the level stays where it was", now["brightness"]["level"] == 0)
    status, _ = slide(-2)
    check("asking again sends it", status == 200 and state()["brightness"]["level"] == -2)
    slide(0)

    budget = board.rig.budget
    kept = budget.count
    budget.count = budget.limit
    try:
        mark = MOCK.mark()
        status, data = slide(-1)
        check("with the day's requests used up the slider is refused and sends nothing",
              status == 409 and not MOCK.since(mark) and state()["brightness"]["level"] == 0, (status, data))
    finally:
        budget.count = kept

    mark = MOCK.mark()
    MOCK.fail_next(1)
    status, _ = apply("reading")
    check("a scene that fails part way is no longer the current scene",
          status == 502 and state()["current"] is None, status)
    apply("sunset")


def check_moving(board: sb.Board) -> None:
    section("The slider on a moving scene")
    slide(-1)
    mark = MOCK.mark()
    status, data = apply("aurora", 30)
    sent = MOCK.wait_for(mark, 9)
    check("a moving scene starts at the slider's level: 33",
          status == 200 and brightness(sent) == all_three(at(AURORA, -1)), brightness(sent))
    check("its message says which level", data.get("text") == "Aurora started, 1 level dimmer", data.get("text"))
    now = state()
    check("it is running, and is the current scene",
          now["running"] and now["running"]["scene"] == "aurora" and now["current"]["moving"] is True)
    check("the page is told nothing it should not see", "token" not in now["running"] and "token" not in now["current"])

    mark = MOCK.mark()
    status, _ = slide(2)
    sent = [c for c in MOCK.since(mark) if c["instance"] == "brightness"]
    check("the slider moves a running scene's lamps: 64",
          status == 200 and len(sent) == 3 and brightness(sent) == all_three(at(AURORA, 2)), brightness(sent))
    check("and the scene keeps running", bool(state()["running"]))

    status, data, _ = call("POST", "/api/stop", {})
    check("Stop still ends it", status == 200 and data.get("text") == "Aurora stopped" and not state()["running"], data)
    mark = MOCK.mark()
    status, _ = slide(0)
    sent = MOCK.since(mark)
    check("a stopped scene's lamps are still lit, so the slider still moves them: 45",
          status == 200 and kinds(sent) == ["brightness"] and brightness(sent) == all_three(45), sent)

    mark = MOCK.mark()
    apply("tide", 30)
    MOCK.wait_for(mark, 9)
    mark = MOCK.mark()
    status, _ = slide(-2)
    sent = [c for c in MOCK.since(mark) if c["instance"] == "brightness"]
    check("in a scene that is part still and part moving, all three lamps follow: 27",
          status == 200 and brightness(sent) == all_three(at(TIDE, -2)), brightness(sent))
    mark = MOCK.mark()
    status, _ = apply("sunset")
    sent = MOCK.since(mark)
    check("tapping a still scene ends the moving one and sends the new one at the level: 30",
          status == 200 and not state()["running"] and brightness(sent) == all_three(at(SUNSET, -2)), brightness(sent))
    slide(0)


def check_turns(board: sb.Board) -> None:
    section("One command at a time per lamp")
    cloud = board.rig.cloud
    device = DEVICES["floor_lamp"]
    MOCK.busiest.clear()
    MOCK.delay = 0.12
    try:
        threads = [threading.Thread(target=cloud.control, args=("H6073", device, gs.CAP_RANGE, "brightness", 40 + i))
                   for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        check("four commands sent to one lamp at the same moment arrive one at a time",
              MOCK.busiest.get(device) == 1, MOCK.busiest)
        MOCK.busiest.clear()
        started = time.monotonic()
        board.rig.together([lambda l=light: board.rig.brightness(l, 50) for light in board.cfg.lights.values()])
        took = time.monotonic() - started
        check("three lamps are still sent to side by side", took < 0.30, f"{took:.2f}s")
    finally:
        MOCK.delay = 0.0


def check_command_line(folder: Path) -> None:
    section("The board's --check")
    mark, lookups = MOCK.mark(), len(MOCK.lookups)
    done = subprocess.run([sys.executable, str(ROOT / "scene_board.py"), "--check", "-c", str(folder / "scenes.yaml")],
                          capture_output=True, text=True, timeout=60)
    check("--check loads everything and exits cleanly", done.returncode == 0, done.stderr or done.stdout)
    check("it says what the slider will do",
          "Brightness slider: 9 levels, from 0.3 to 2 times what a scene says" in done.stdout, done.stdout)
    check("and sends nothing", not MOCK.since(mark) and len(MOCK.lookups) == lookups)


def main() -> int:
    global PORT
    verbose = "-v" in sys.argv[1:]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        PORT = probe.getsockname()[1]
    folder = Path(tempfile.mkdtemp(prefix="scene-board-checks-"))
    (folder / "scenes.yaml").write_text(SCENES.format(port=PORT, host=TAILNET_NAME, **DEVICES), encoding="utf-8")

    chatter = io.StringIO()
    server = None
    try:
        with contextlib.redirect_stdout(chatter):
            cfg, board, port, hosts, assets = sb.build(str(folder / "scenes.yaml"))
            server = sb.BoardServer(port, board, hosts, assets)
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            print(f"Checks for the scene board {gs.__version__}, against a mock of Govee at {MOCK.url}", file=REAL_OUT)
            check_scale()
            check_settings()
            check_start(board)
            check_still(board)
            check_effects(board)
            check_off(board)
            check_refusals(board)
            check_moving(board)
            check_turns(board)
            check_command_line(folder)
            board.shutdown()
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()
        MOCK.close()
        shutil.rmtree(folder, ignore_errors=True)

    if verbose:
        print("\nWhat the board printed:\n" + chatter.getvalue(), file=REAL_OUT)
    total = len(PASSED) + len(FAILED)
    print(f"\n{total} checks, {len(FAILED)} failed.", file=REAL_OUT)
    for name in FAILED:
        print(f"  failed: {name}", file=REAL_OUT)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
