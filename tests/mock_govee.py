#!/usr/bin/env python3
"""
mock_govee.py - a stand-in for Govee's cloud API, for testing without the lamps.

It answers the four addresses govee_scenes.py uses, accepts every command and
writes each one down. Nothing here knows a real key or a real lamp: the scene
names it lists are invented to match scenes.yaml, and it is not a copy of what
Govee returned for the real account.

    mock = MockGovee()          # listens on 127.0.0.1, on a free port
    mock.url                    # put this in GOVEE_API_BASE before importing govee_scenes
    mock.commands               # every command received, oldest first
    mock.fail_next(1)           # the next command is refused, as Govee can refuse one
    mock.close()

Standard library only.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List

PREFIX = "/router/api/v1"

BUILT_IN = ["Fire", "Aurora", "Forest", "Ocean", "Night", "Star", "Universe"]
DIY = ["New effect"]


def _options(names: List[str], first: int) -> List[dict]:
    return [{"name": name, "value": {"id": first + i, "paramId": first + 100 + i}} for i, name in enumerate(names)]


class MockGovee:
    def __init__(self) -> None:
        self.commands: List[Dict[str, Any]] = []
        self.lookups: List[str] = []        # scene-list and device-list requests
        self.delay = 0.0                    # seconds each command takes to answer
        self.busiest: Dict[str, int] = {}   # most commands seen in flight at once, per lamp
        self._in_flight: Dict[str, int] = {}
        self._failures = 0
        self._failure_status = 500
        self._lock = threading.Lock()
        mock = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                pass

            def _reply(self, status: int, payload: dict) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path == PREFIX + "/user/devices":
                    with mock._lock:
                        mock.lookups.append("devices")
                    self._reply(200, {"code": 200, "message": "success", "data": []})
                else:
                    self._reply(404, {"code": 404, "message": "no such address"})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                payload = body.get("payload") or {}
                device = str(payload.get("device") or "")
                if self.path == PREFIX + "/device/control":
                    capability = payload.get("capability") or {}
                    with mock._lock:
                        refuse = mock._failures > 0
                        if refuse:
                            mock._failures -= 1
                        else:
                            mock._in_flight[device] = mock._in_flight.get(device, 0) + 1
                            mock.busiest[device] = max(mock.busiest.get(device, 0), mock._in_flight[device])
                    if refuse:
                        self._reply(mock._failure_status, {"code": mock._failure_status, "message": "refused by the mock"})
                        return
                    if mock.delay:
                        time.sleep(mock.delay)
                    with mock._lock:
                        mock._in_flight[device] -= 1
                        mock.commands.append({"device": device, "sku": payload.get("sku"),
                                              "type": capability.get("type"),
                                              "instance": capability.get("instance"),
                                              "value": capability.get("value"),
                                              "at": time.monotonic()})
                    self._reply(200, {"code": 200, "msg": "success", "capability": capability})
                elif self.path == PREFIX + "/device/scenes":
                    with mock._lock:
                        mock.lookups.append("scenes")
                    self._reply(200, {"code": 200, "msg": "success", "payload": {"capabilities": [
                        {"type": "devices.capabilities.dynamic_scene", "instance": "lightScene",
                         "parameters": {"dataType": "ENUM", "options": _options(BUILT_IN, 1)}}]}})
                elif self.path == PREFIX + "/device/diy-scenes":
                    with mock._lock:
                        mock.lookups.append("diy")
                    self._reply(200, {"code": 200, "msg": "success", "payload": {"capabilities": [
                        {"type": "devices.capabilities.dynamic_scene", "instance": "diyScene",
                         "parameters": {"dataType": "ENUM", "options": _options(DIY, 9000)}}]}})
                else:
                    self._reply(404, {"code": 404, "message": "no such address"})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05},
                                        daemon=True)
        self._thread.start()

    # -- what a test asks of it ------------------------------------------------

    def fail_next(self, count: int = 1, status: int = 500) -> None:
        with self._lock:
            self._failures, self._failure_status = count, status

    def mark(self) -> int:
        """A place in the list of commands, to read what arrives after it."""
        with self._lock:
            return len(self.commands)

    def since(self, mark: int) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self.commands[mark:])

    def wait_for(self, mark: int, count: int, seconds: float = 8.0) -> List[Dict[str, Any]]:
        """Wait until `count` commands have arrived after `mark`, then return them."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = self.since(mark)
            if len(got) >= count:
                return got
            time.sleep(0.02)
        return self.since(mark)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
