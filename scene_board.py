#!/usr/bin/env python3
"""
scene_board.py - a private page of scene tiles for govee_scenes.py.

    python scene_board.py            start the board
    python scene_board.py --check    load everything, say what would be served, and exit

Then open http://127.0.0.1:8377/ on this computer. Tap a tile and the scene is
sent to the lamps, exactly as `govee_scenes.py apply` would send it.

What this file holds itself to (CLAUDE.md, section 4):

  - It listens on 127.0.0.1 and nowhere else. No setting widens that. A phone
    reaches it through Tailscale Serve, which forwards to this address.
  - It starts the scene that was tapped. Nothing in it picks a scene.
  - It reads scenes.yaml and the Govee key, and nothing else.

Settings live in an optional `board:` section of scenes.yaml:

    board:
      port: 8377
      hosts: []     # other names the page is opened under, such as the
                    # desktop's Tailscale name

Requires Python 3.9+ and PyYAML, the same as govee_scenes.py, from this tool's
own environment (.venv; see Setup in README.md). On Windows, start-board.bat
starts the board with it. Restart the board after editing scenes.yaml.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import govee_scenes as gs

BIND = "127.0.0.1"            # the only address this service listens on
DEFAULT_PORT = 8377
RUN_MINUTES = (30, 60, 120)   # an animated scene always gets one of these
DEFAULT_MINUTES = 60
MAX_BODY = 4096               # bytes accepted in a request body
ACTION_HEADER = "X-Scene-Board"

ASSET_DIR = Path(__file__).resolve().parent / "board"
ASSETS: Dict[str, Tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/board.css": ("board.css", "text/css; charset=utf-8"),
    "/board.js": ("board.js", "text/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class BoardError(Exception):
    """A request the board will not or cannot carry out."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def load_board_settings(path: Path) -> Tuple[int, List[str]]:
    """Read the optional `board:` section of scenes.yaml: (port, extra hosts)."""
    raw = gs.yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    section = raw.get("board") or {}
    if not isinstance(section, dict):
        raise gs.ConfigError("board: expected settings such as port and hosts.")
    unknown = set(section) - {"port", "hosts"}
    if unknown:
        raise gs.ConfigError(f"board: unknown setting(s) {sorted(unknown)}. "
                             f"The board has no setting for the address it listens on.")
    port = section.get("port", DEFAULT_PORT)
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise gs.ConfigError("board: port must be a whole number from 1024 to 65535.")
    hosts = section.get("hosts") or []
    if not isinstance(hosts, list) or not all(isinstance(h, str) and h.strip() for h in hosts):
        raise gs.ConfigError("board: hosts must be a list of names, for example "
                             '["my-desktop.example.ts.net"].')
    cleaned = []
    for host in hosts:
        name = host.strip().lower().rstrip(".")
        if "/" in name or ":" in name or " " in name:
            raise gs.ConfigError(f'board: hosts takes bare names without "https://" or a port, got "{host}".')
        cleaned.append(name)
    return port, cleaned


def host_name(value: str) -> str:
    """The name part of a Host header or URL authority, lower case, no port."""
    value = (value or "").strip().lower()
    if value.startswith("["):                # an IPv6 literal such as [::1]:8377
        return value.split("]", 1)[0] + "]"
    return value.rsplit(":", 1)[0].rstrip(".") if ":" in value else value.rstrip(".")


# --------------------------------------------------------------------------
# What a scene looks like on a tile
# --------------------------------------------------------------------------

def kelvin_hex(kelvin: int) -> str:
    """An approximate screen colour for a white temperature, for tiles only."""
    t = min(max(kelvin, 1000), 12000) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255.0
    clamp = lambda v: int(min(max(v, 0), 255))  # noqa: E731
    return gs.hexstr((clamp(r), clamp(g), clamp(b)))


def title_of(name: str) -> str:
    text = name.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def lamp_view(alias: str, spec: Optional[gs.Spec]) -> Dict[str, Any]:
    view: Dict[str, Any] = {"alias": alias, "kind": "unchanged", "colors": [], "label": "", "brightness": None}
    if spec is None:
        return view
    view["brightness"] = spec.brightness
    if spec.off:
        view["kind"] = "off"
    elif spec.scene or spec.diy or spec.snapshot:
        view["kind"] = "effect"
        view["label"] = spec.scene or spec.diy or spec.snapshot
    elif spec.gradient:
        view["kind"], view["colors"] = "color", [gs.hexstr(spec.gradient[0])]
    elif spec.kelvin:
        view["kind"], view["colors"], view["label"] = "white", [kelvin_hex(spec.kelvin)], f"{spec.kelvin}K"
    elif spec.color:
        view["kind"], view["colors"] = "color", [gs.hexstr(spec.color)]
    return view


def scene_view(cfg: gs.Config, scene: gs.Scene) -> Dict[str, Any]:
    moving: List[str] = []
    if scene.animate:
        moving = scene.animate.targets or [a for a in cfg.lights if a not in scene.lights]
    lamps = []
    for alias in cfg.lights:
        if alias in moving and scene.animate:
            lamps.append({"alias": alias, "kind": "moving", "label": scene.animate.mode,
                          "colors": [gs.hexstr(c) for c in scene.animate.palette],
                          "brightness": scene.brightness})
        else:
            lamps.append(lamp_view(alias, scene.lights.get(alias)))
    if scene.animate:
        group = "moving"
    elif any(lamp["kind"] == "effect" for lamp in lamps):
        group = "effects"
    else:
        group = "colours"
    return {"name": scene.name, "title": title_of(scene.name), "description": scene.description,
            "group": group, "lamps": lamps}


# --------------------------------------------------------------------------
# The board: one rig, one action at a time
# --------------------------------------------------------------------------

class Board:
    def __init__(self, cfg: gs.Config, cache: gs.Cache):
        self.cfg = cfg
        self.rig = gs.Rig(cfg, cache, dry_run=False)
        self._state = threading.Lock()     # guards running and last
        self._action = threading.Lock()    # one apply, stop or off at a time
        self._worker: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.running: Optional[Dict[str, Any]] = None
        self.last: Optional[Dict[str, Any]] = None

    # -- what the page reads -------------------------------------------------

    def scenes(self) -> Dict[str, Any]:
        return {"version": gs.__version__,
                "lamps": list(self.cfg.lights),
                "scenes": [scene_view(self.cfg, s) for s in self.cfg.scenes.values()],
                "run_minutes": list(RUN_MINUTES),
                "default_minutes": DEFAULT_MINUTES}

    def state(self) -> Dict[str, Any]:
        with self._state:
            running = dict(self.running) if self.running else None
            last = dict(self.last) if self.last else None
        if running:
            running.pop("token", None)
        return {"now": time.time(),
                "busy": self._action.locked(),
                "running": running,
                "last": last,
                "budget": {"remaining": max(self.rig.budget.remaining(), 0),
                           "limit": self.cfg.settings.daily_request_budget}}

    # -- plumbing ------------------------------------------------------------

    def _record(self, action: str, scene: Optional[str], ok: bool, text: str) -> None:
        with self._state:
            self.last = {"action": action, "scene": scene, "ok": ok, "text": text, "at": time.time()}
        say(text if ok else f"FAILED  {text}")

    def _halt(self) -> Optional[str]:
        """End a running animation. Returns its scene name, or None if nothing ran.

        Raises BoardError if the animation has not let go in time."""
        worker = self._worker
        if worker is None or not worker.is_alive():
            return None
        with self._state:
            name = self.running["scene"] if self.running else None
        self._stop.set()
        worker.join(timeout=25)
        if worker.is_alive():
            raise BoardError(503, "The last scene is still finishing a command. Try again in a moment.")
        return name

    def _begin(self) -> None:
        if not self._action.acquire(timeout=12):
            raise BoardError(503, "The board is busy with another command. Try again in a moment.")

    def _need_budget(self) -> None:
        if self.rig.budget.remaining() <= 0:
            raise BoardError(409, "Today's Govee requests are used up. They come back as the 24-hour window moves on.")

    # -- what the page asks for ----------------------------------------------

    def apply(self, name: Any, minutes: Any) -> Dict[str, Any]:
        scene = self.cfg.scenes.get(name) if isinstance(name, str) else None
        if scene is None:
            raise BoardError(404, f'There is no scene called "{name}". Restart the board if scenes.yaml changed.')
        title = title_of(scene.name)
        if scene.animate:
            if minutes is None:
                minutes = DEFAULT_MINUTES
            if isinstance(minutes, bool) or minutes not in RUN_MINUTES:
                choices = ", ".join(str(m) for m in RUN_MINUTES)
                raise BoardError(400, f"{title} moves, so it needs a run time in minutes: {choices}.")
        elif minutes is not None:
            raise BoardError(400, f"{title} does not move, so it takes no run time.")

        self._begin()
        try:
            self._halt()
            self._need_budget()
            if scene.animate:
                self._start_animation(scene, int(minutes))
                return {"ok": True, "text": f"{title} started"}
            try:
                gs.apply_scene(self.rig, scene)
            except (gs.GoveeError, gs.ConfigError) as err:
                self._record("apply", scene.name, False, f"{title} failed: {err}")
                raise BoardError(502, f"{title} failed: {err}") from None
            self._record("apply", scene.name, True, f"{title} sent to Govee")
            return {"ok": True, "text": f"{title} sent to Govee"}
        finally:
            self._action.release()

    def _start_animation(self, scene: gs.Scene, minutes: int) -> None:
        title = title_of(scene.name)
        stop = threading.Event()
        token = object()
        self._stop = stop
        now = time.time()
        with self._state:
            self.running = {"scene": scene.name, "title": title, "since": now,
                            "until": now + minutes * 60, "token": token}

        def run() -> None:
            ok, text = True, ""
            try:
                reason = gs.apply_scene(self.rig, scene, minutes, stop)
                text = f"{title} stopped" if reason == "stopped" else f"{title} ended: {reason}"
            except (gs.GoveeError, gs.ConfigError) as err:
                ok, text = False, f"{title} failed: {err}"
            except Exception as err:   # keep the board up whatever one scene does
                ok, text = False, f"{title} failed unexpectedly: {type(err).__name__}: {err}"
            finally:
                self.rig.quiet = False
                with self._state:
                    if self.running and self.running.get("token") is token:
                        self.running = None
            self._record("ended", scene.name, ok, text)

        say(f"{title} started for {minutes} minutes")
        self._worker = threading.Thread(target=run, name=f"scene-{scene.name}", daemon=True)
        self._worker.start()

    def stop(self) -> Dict[str, Any]:
        self._begin()
        try:
            name = self._halt()
        finally:
            self._action.release()
        if name is None:
            return {"ok": True, "text": "Nothing was running"}
        return {"ok": True, "text": f"{title_of(name)} stopped"}

    def off(self) -> Dict[str, Any]:
        self._begin()
        try:
            self._halt()
            lights = list(self.cfg.lights.values())
            try:
                self.rig.resolve(lights)
                self.rig.together([lambda l=light: self.rig.power(l, False) for light in lights])
            except (gs.GoveeError, gs.ConfigError) as err:
                self._record("off", None, False, f"Lights off failed: {err}")
                raise BoardError(502, f"Lights off failed: {err}") from None
            self._record("off", None, True, "Lights off sent to Govee")
            return {"ok": True, "text": "Lights off sent to Govee"}
        finally:
            self._action.release()

    def shutdown(self) -> None:
        self._stop.set()
        worker = self._worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=5)
        self.rig.lan.close()


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

class BoardServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, SO_REUSEADDR would let a second program take the same port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port: int, board: Board, hosts: List[str], assets: Dict[str, Tuple[bytes, str]]):
        self.board = board
        self.assets = assets
        self.allowed_hosts = {"127.0.0.1", "localhost", *hosts}
        super().__init__((BIND, port), Handler)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
        if self.socket.getsockname()[0] != BIND:   # belt and braces
            raise RuntimeError(f"refusing to listen on {self.socket.getsockname()[0]}")

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Say nothing when a browser simply goes away; show anything else in full.

        A phone that sleeps, or a tab that closes, drops its connection, and on
        Windows that arrives here as a connection reset. It is not a fault."""
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionError, TimeoutError)):
            return
        say("a request failed in a way the board did not expect:")
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: BoardServer
    protocol_version = "HTTP/1.1"
    server_version = "SceneBoard"
    sys_version = ""
    timeout = 20

    def log_message(self, *args: Any) -> None:   # the board prints its own lines
        pass

    # -- replies -------------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: Dict[str, Any]) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def _refuse(self, status: int, text: str) -> None:
        self.close_connection = True
        self._json(status, {"ok": False, "text": text})

    # -- checks --------------------------------------------------------------

    def _host_ok(self) -> bool:
        name = host_name(self.headers.get("Host", ""))
        if name in self.server.allowed_hosts:
            return True
        say(f'refused a request addressed to "{name or "(no name)"}". If that is this computer\'s '
            f"Tailscale name, add it under board: hosts: in scenes.yaml and restart the board.")
        self._refuse(403, "This board does not answer to that address.")
        return False

    def _origin_ok(self) -> bool:
        """A change must come from the board's own page, not from another site."""
        site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if site and site not in ("same-origin", "none"):
            return False
        origin = self.headers.get("Origin")
        if origin is not None:
            parts = urlsplit(origin)
            if parts.scheme not in ("http", "https") or host_name(parts.netloc) not in self.server.allowed_hosts:
                return False
        return self.headers.get(ACTION_HEADER) == "1"

    # -- methods -------------------------------------------------------------

    def do_GET(self) -> None:
        if not self._host_ok():
            return
        path = urlsplit(self.path).path
        if path in self.server.assets:
            body, content_type = self.server.assets[path]
            self._send(200, body, content_type)
        elif path == "/api/scenes":
            self._json(200, self.server.board.scenes())
        elif path == "/api/state":
            self._json(200, self.server.board.state())
        else:
            self._json(404, {"ok": False, "text": "There is nothing at that address."})

    do_HEAD = do_GET

    def do_POST(self) -> None:
        if not self._host_ok():
            return
        if not self._origin_ok():
            say("refused a change that did not come from the board's own page")
            self._refuse(403, "Changes are accepted from the board's own page only.")
            return
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            self._refuse(415, "Send JSON.")
            return
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self._refuse(411, "A Content-Length is needed.")
            return
        if not 0 <= length <= MAX_BODY:
            self._refuse(413, "That request is too large.")
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"ok": False, "text": "That request is not valid JSON."})
            return
        if not isinstance(body, dict):
            self._json(400, {"ok": False, "text": "That request is not valid JSON."})
            return

        board = self.server.board
        path = urlsplit(self.path).path
        try:
            if path == "/api/apply":
                reply = board.apply(body.get("scene"), body.get("minutes"))
            elif path == "/api/stop":
                reply = board.stop()
            elif path == "/api/off":
                reply = board.off()
            else:
                self._json(404, {"ok": False, "text": "There is nothing at that address."})
                return
        except BoardError as err:
            self._json(err.status, {"ok": False, "text": err.message, "state": board.state()})
            return
        reply["state"] = board.state()
        self._json(200, reply)

    def _method_not_allowed(self) -> None:
        self._refuse(405, "The board answers GET and POST only.")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _method_not_allowed


# --------------------------------------------------------------------------
# Starting up
# --------------------------------------------------------------------------

def load_assets() -> Dict[str, Tuple[bytes, str]]:
    assets: Dict[str, Tuple[bytes, str]] = {}
    for route, (filename, content_type) in ASSETS.items():
        path = ASSET_DIR / filename
        if not path.is_file():
            raise gs.ConfigError(f"The board's page is incomplete: {path} is missing.")
        assets[route] = (path.read_bytes(), content_type)
    return assets


def in_own_environment() -> bool:
    """True when this is running on the Python in .venv beside this file."""
    own = Path(__file__).resolve().parent / ".venv"
    try:
        return Path(sys.prefix).resolve() == own.resolve()
    except OSError:
        return False


def build(config: Optional[str]) -> Tuple[gs.Config, Board, int, List[str], Dict[str, Tuple[bytes, str]]]:
    cfg = gs.load_config(gs.find_config(config))
    port, hosts = load_board_settings(cfg.path)
    cache = gs.Cache(cfg.folder / gs.CACHE_FILE)
    gs.enrich_lights(cfg, cache)
    unfilled = [light.alias for light in cfg.lights.values() if light.placeholder]
    if unfilled:
        raise gs.ConfigError(f"These lights still have placeholder IDs: {', '.join(unfilled)}. "
                             f"Run `govee_scenes.py discover --write` first.")
    if cfg.settings.transport != "lan" and not gs.load_api_key(cfg.folder):
        raise gs.ConfigError("No Govee API key was found. Set GOVEE_API_KEY or add it to a .env file "
                             "beside scenes.yaml.")
    return cfg, Board(cfg, cache), port, hosts, load_assets()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="scene_board", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-c", "--config", help="path to scenes.yaml (default: beside this script)")
    parser.add_argument("--check", action="store_true",
                        help="load everything, say what would be served, and exit without listening")
    parser.add_argument("--version", action="version", version=f"scene_board {gs.__version__}")
    args = parser.parse_args(argv)

    try:
        cfg, board, port, hosts, assets = build(args.config)
    except gs.ConfigError as err:
        print(f"config error: {err}", file=sys.stderr)
        return 2

    names = ", ".join(["127.0.0.1", "localhost", *hosts])
    print(f"Scene board {gs.__version__}")
    print(f"  Python {platform.python_version()}: {sys.executable}")
    if not in_own_environment():
        print("  note: this is not the tool's own environment (.venv beside this file). "
              "See Setup in README.md.")
    print(f"  {len(cfg.scenes)} scenes from {cfg.path.name}, for {len(cfg.lights)} lamps.")
    print(f"  Govee requests left today: {max(board.rig.budget.remaining(), 0)} "
          f"of {cfg.settings.daily_request_budget}.")
    print(f"  Answers to these names only: {names}.")
    if args.check:
        print(f"  Check only: it would listen on http://{BIND}:{port}/ and nowhere else.")
        return 0

    try:
        server = BoardServer(port, board, hosts, assets)
    except OSError as err:
        print(f"error: could not listen on {BIND}:{port} ({err}). Is the board already running?",
              file=sys.stderr)
        return 1
    print(f"  Open on this computer:  http://{BIND}:{port}/")
    print("  It listens on this computer only. A phone reaches it through Tailscale Serve.")
    print("  Leave this window open. Press Ctrl+C to stop the board.\n", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping the board. The lamps stay as they are.")
    finally:
        board.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
