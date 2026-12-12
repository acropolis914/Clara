#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

"""Socket.IO control surface for the Clara rack.

Dev harness: the host owns the engine, the browser is a plain client. The
socket server runs on its own asyncio thread, but every call into the host API
happens on the Qt GUI thread (ADR-001). Commands arrive on a queue and are
drained by a QTimer; parameter changes coming back from the engine are
coalesced and broadcast to every connected client.

    carla --web-control            # 127.0.0.1:8765
    carla --web-control 9000       # custom port
"""

import asyncio
import queue
import threading

import socketio
from aiohttp import web

from qt_compat import QObject, QTimer

DEFAULT_PORT = 8765
# One snapshot per plugin is capped so a 900-parameter sfizz instance does not
# stall the first paint of the dev UI.
MAX_PARAMS_PER_PLUGIN = 96
# Coalesce engine parameter changes into at most 30 broadcasts per second.
FLUSH_MS = 33
# Snapshot values are re-read at this rate so changes made in the Qt rack (which
# do not come back through the engine callback) still reach the browser.
POLL_MS = 250


class WebControl(QObject):
    def __init__(self, host_window, host="127.0.0.1", port=DEFAULT_PORT, parent=None):
        super().__init__(parent)
        self.host_window = host_window
        self.host = host_window.host
        self.address = host
        self.port = int(port)

        self._loop = None
        self._inbox = queue.Queue()
        self._pending_params = {}
        self._pending_snapshot = False
        self._clients = 0
        # (plugin_id, parameter_id) -> last value we told clients about. Used by
        # the poll below because the engine does not echo programmatic parameter
        # sets back through ParameterValueChangedCallback.
        self._known = {}
        self._poll_keys = []

        self._sio = socketio.AsyncServer(
            async_mode="aiohttp",
            cors_allowed_origins="*",
            logger=False,
            engineio_logger=False,
        )
        self._app = web.Application()
        self._sio.attach(self._app)
        self._sio.on("connect", self._on_connect)
        self._sio.on("disconnect", self._on_disconnect)
        self._sio.on("rack", self._on_rack)
        self._sio.on("set", self._on_set)

        self._thread = None
        self._timer = QTimer(self)
        self._timer.setInterval(FLUSH_MS)
        self._timer.timeout.connect(self._drain)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(POLL_MS)
        self._poll_timer.timeout.connect(self._poll_values)

    # -- lifecycle -------------------------------------------------------

    def start(self):
        if self._thread is not None:
            return
        self.host.ParameterValueChangedCallback.connect(self._queue_param_change)
        self.host.PluginAddedCallback.connect(self._queue_snapshot)
        self.host.PluginRemovedCallback.connect(self._queue_snapshot)
        self._thread = threading.Thread(target=self._run_server, name="clara-web-control", daemon=True)
        self._thread.start()
        self._timer.start()
        self._poll_timer.start()

    def stop(self):
        self._timer.stop()
        self._poll_timer.stop()
        loop = self._loop
        if loop is not None:
            loop.call_soon_threadsafe(loop.stop)

    def _run_server(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        runner = web.AppRunner(self._app)
        loop.run_until_complete(runner.setup())
        site = web.TCPSite(runner, self.address, self.port)
        loop.run_until_complete(site.start())
        print("WebControl: listening on http://%s:%d" % (self.address, self.port))
        try:
            loop.run_forever()
        finally:
            loop.run_until_complete(runner.cleanup())

    def _emit_to(self, sid, event, payload):
        loop = self._loop
        if loop is None or sid is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._sio.emit(event, payload, to=sid), loop)
        except RuntimeError:
            pass

    def _emit(self, event, payload):
        loop = self._loop
        if loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._sio.emit(event, payload), loop)
        except RuntimeError:
            pass

    # -- socket handlers (server thread) ---------------------------------

    async def _on_connect(self, sid, environ):
        self._inbox.put(("connect", sid))

    async def _on_disconnect(self, sid, *args):
        self._inbox.put(("disconnect", sid))

    async def _on_rack(self, sid):
        self._inbox.put(("rack", sid))

    async def _on_set(self, sid, data):
        self._inbox.put(("set", data))

    # -- engine callbacks (GUI thread) -----------------------------------

    def _queue_param_change(self, plugin_id, parameter_id, value):
        key = (plugin_id, parameter_id)
        self._pending_params[key] = float(value)
        self._known[key] = float(value)

    def _queue_snapshot(self, *args):
        self._pending_snapshot = True

    # -- GUI-thread draining ---------------------------------------------

    def _drain(self):
        while True:
            try:
                item = self._inbox.get_nowait()
            except queue.Empty:
                break
            kind = item[0]
            if kind == "connect":
                self._clients += 1
                self._emit_to(item[1], "rack", self._build_snapshot())
            elif kind == "disconnect":
                self._clients = max(0, self._clients - 1)
            elif kind == "rack":
                self._emit_to(item[1], "rack", self._build_snapshot())
            elif kind == "set":
                self._apply_set(item[1])

        if self._pending_params:
            changes = [
                {"plugin": plugin_id, "param": param_id, "value": value}
                for (plugin_id, param_id), value in self._pending_params.items()
            ]
            self._pending_params.clear()
            self._emit("params", changes)

        if self._pending_snapshot:
            self._pending_snapshot = False
            self._emit("rack", self._build_snapshot())

    def _poll_values(self):
        """Push changes that never come back through the engine callback."""
        if self._clients <= 0 or not self._poll_keys:
            return
        changed = {}
        for plugin_id, parameter_id in self._poll_keys:
            try:
                value = float(self.host.get_current_parameter_value(plugin_id, parameter_id))
            except Exception:
                continue
            previous = self._known.get((plugin_id, parameter_id))
            if previous is None or abs(value - previous) > 1e-4:
                changed[(plugin_id, parameter_id)] = value
        if changed:
            self._known.update(changed)
            self._pending_params.update(changed)

    def _plugin_count(self):
        return int(self.host.get_current_plugin_count())

    def _apply_set(self, data):
        try:
            plugin_id = int(data["plugin"])
            parameter_id = int(data["param"])
            value = float(data["value"])
        except (KeyError, TypeError, ValueError):
            return
        if not (0 <= plugin_id < self._plugin_count()):
            return
        if not (0 <= parameter_id < self.host.get_parameter_count(plugin_id)):
            return
        self.host.set_parameter_value(plugin_id, parameter_id, value)
        # Some hosts do not echo programmatic sets back through the engine
        # callback, so broadcast the read-back value ourselves.
        try:
            readback = float(self.host.get_current_parameter_value(plugin_id, parameter_id))
            self._known[(plugin_id, parameter_id)] = readback
            self._pending_params[(plugin_id, parameter_id)] = readback
            # Updates any open plugin edit dialog, and refreshes the rack slot's
            # inline parameter list so both frontends show the same value.
            self.host.ParameterValueChangedCallback.emit(plugin_id, parameter_id, readback)
            item = self.host_window.getPluginItem(plugin_id)
            widget = item.getWidget() if item is not None else None
            sync = getattr(widget, "syncSliderValues", None)
            if sync is not None:
                sync()
        except Exception:
            pass

    # -- snapshot --------------------------------------------------------

    def _build_snapshot(self):
        self._known = {}
        self._poll_keys = []
        plugins = []
        for plugin_id in range(self._plugin_count()):
            info = self.host.get_plugin_info(plugin_id)
            entry = {
                "id": plugin_id,
                "name": info.get("name") or ("Plugin %d" % plugin_id),
                "type": info.get("type", ""),
                "active": bool(self.host.get_internal_parameter_value(plugin_id, 1) >= 0.5),
                "params": [],
            }
            parameter_count = self.host.get_parameter_count(plugin_id)
            for parameter_id in range(parameter_count):
                if len(entry["params"]) >= MAX_PARAMS_PER_PLUGIN:
                    break
                ranges = self.host.get_parameter_ranges(plugin_id, parameter_id)
                if ranges is None or ranges["max"] <= ranges["min"]:
                    continue
                pinfo = self.host.get_parameter_info(plugin_id, parameter_id)
                value = float(self.host.get_current_parameter_value(plugin_id, parameter_id))
                entry["params"].append({
                    "i": parameter_id,
                    "name": (pinfo.get("name") or pinfo.get("symbol") or "#%d" % parameter_id),
                    "min": float(ranges["min"]),
                    "max": float(ranges["max"]),
                    "def": float(ranges["def"]),
                    "step": float(ranges.get("step") or 0.0),
                    "value": value,
                })
                self._known[(plugin_id, parameter_id)] = value
                self._poll_keys.append((plugin_id, parameter_id))
            plugins.append(entry)
        return {"plugins": plugins, "maxParams": MAX_PARAMS_PER_PLUGIN}
