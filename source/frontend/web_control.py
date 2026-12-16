#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

"""Socket.IO control surface for the Clara rack.

Dev harness: the host owns the engine, the browser is a plain client. The
socket server runs on its own asyncio thread, but every call into the host API
happens on the Qt GUI thread (ADR-001). Commands arrive on a queue and are
drained by a QTimer; parameter changes coming back from the engine are
coalesced and broadcast to every connected client.

    carla --web-control            # 127.0.0.1:11111
    carla --web-control 9000       # custom port
"""

import asyncio
import os
import queue
import threading

import socketio
from aiohttp import web

from qt_compat import QObject, QTimer
from carla_backend import PARAMETER_ACTIVE, PARAMETER_DRYWET, PARAMETER_VOLUME

DEFAULT_PORT = 11111
# One snapshot per plugin is capped so a 900-parameter sfizz instance does not
# stall the first paint of the dev UI.
MAX_PARAMS_PER_PLUGIN = 96
# Coalesce engine parameter changes into at most 30 broadcasts per second.
FLUSH_MS = 33
# Snapshot values are re-read at this rate so changes made in the Qt rack (which
# do not come back through the engine callback) still reach the browser.
POLL_MS = 250


def find_webui_dir():
    """Locate the built Svelte bundle, if any, to serve at the same address."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.environ.get("CLARA_WEBUI_DIR"),
        os.path.join(here, "..", "..", "webui", "dist"),
        os.path.join(here, "webui"),
        "/usr/share/carla/webui",
    ]
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, "index.html")):
            return os.path.abspath(path)
    return None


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
        self._known_internal = {}
        self._poll_keys = []
        self._known_internal = {}
        self._pending_internal = {}
        self._known_patchbay = None
        self._pending_patchbay = None

        # The socket server and aiohttp app are created inside the server thread:
        # both bind to the running event loop, so a restart needs fresh objects.
        self._sio = None
        self._app = None

        self._thread = None
        self._running = False
        self._signals_connected = False
        self._timer = QTimer(self)
        self._timer.setInterval(FLUSH_MS)
        self._timer.timeout.connect(self._drain)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(POLL_MS)
        self._poll_timer.timeout.connect(self._poll_values)

    # -- lifecycle -------------------------------------------------------

    def is_running(self):
        return bool(self._running)

    def restart(self, host=None, port=None):
        """Rebind the server to a new address without restarting the app."""
        if host:
            self.address = host
        if port:
            self.port = int(port)
        self.stop()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self.start()

    def start(self):
        if self._thread is not None:
            return
        if not self._signals_connected:
            self._signals_connected = True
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

        sio = socketio.AsyncServer(
            async_mode="aiohttp",
            cors_allowed_origins="*",
            logger=False,
            engineio_logger=False,
        )
        app = web.Application()
        sio.attach(app)
        sio.on("connect", self._on_connect)
        sio.on("disconnect", self._on_disconnect)
        sio.on("rack", self._on_rack)
        sio.on("set", self._on_set)
        sio.on("internal", self._on_internal)
        sio.on("patchbay", self._on_patchbay)
        sio.on("patchbay_move", self._on_patchbay_move)
        sio.on("patchbay_connect", self._on_patchbay_connect)
        sio.on("patchbay_disconnect", self._on_patchbay_disconnect)
        self._sio = sio
        self._app = app

        ui_dir = find_webui_dir()
        if ui_dir is not None:
            index_file = os.path.join(ui_dir, "index.html")
            assets_dir = os.path.join(ui_dir, "assets")
            app.router.add_get("/", lambda request: web.FileResponse(index_file))
            if os.path.isdir(assets_dir):
                app.router.add_static("/assets", assets_dir)
            favicon = os.path.join(ui_dir, "favicon.svg")
            if os.path.isfile(favicon):
                app.router.add_get("/favicon.svg", lambda request: web.FileResponse(favicon))
        else:
            app.router.add_get("/", lambda request: web.Response(
                text="Clara web rack: UI bundle not found. Run `pnpm build` in webui/ "
                     "(or `pnpm dev` and open :5173).",
                content_type="text/plain",
            ))

        runner = web.AppRunner(app)
        loop.run_until_complete(runner.setup())
        site = web.TCPSite(runner, self.address, self.port)
        loop.run_until_complete(site.start())
        print("WebControl: listening on http://%s:%d" % (self.address, self.port))
        try:
            self._running = True
            loop.run_forever()
        finally:
            self._running = False
            loop.run_until_complete(runner.cleanup())

    def _emit_to(self, sid, event, payload):
        loop = self._loop
        if loop is None or self._sio is None or sid is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._sio.emit(event, payload, to=sid), loop)
        except RuntimeError:
            pass

    def _emit(self, event, payload):
        loop = self._loop
        if loop is None or self._sio is None:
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

    async def _on_internal(self, sid, data):
        self._inbox.put(("set_internal", data))

    async def _on_patchbay(self, sid):
        self._inbox.put(("patchbay", sid))

    async def _on_patchbay_move(self, sid, data):
        self._inbox.put(("patchbay_move", data))

    async def _on_patchbay_connect(self, sid, data):
        self._inbox.put(("patchbay_connect", data))

    async def _on_patchbay_disconnect(self, sid, data):
        self._inbox.put(("patchbay_disconnect", data))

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
                self._emit_to(item[1], "patchbay", self._build_patchbay())
            elif kind == "disconnect":
                self._clients = max(0, self._clients - 1)
            elif kind == "rack":
                self._emit_to(item[1], "rack", self._build_snapshot())
            elif kind == "patchbay":
                self._emit_to(item[1], "patchbay", self._build_patchbay())
            elif kind == "set":
                self._apply_set(item[1])
            elif kind == "set_internal":
                self._apply_internal(item[1])
            elif kind == "patchbay_move":
                self._apply_patchbay_move(item[1])
            elif kind == "patchbay_connect":
                self._apply_patchbay_connect(item[1])
            elif kind == "patchbay_disconnect":
                self._apply_patchbay_disconnect(item[1])

        if self._pending_internal:
            changes = [
                dict(values, plugin=plugin_id)
                for plugin_id, values in self._pending_internal.items()
            ]
            self._pending_internal.clear()
            self._emit("internal", changes)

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

        if self._pending_patchbay is not None:
            snapshot = self._pending_patchbay
            self._pending_patchbay = None
            self._emit("patchbay", snapshot)

    def _poll_values(self):
        """Push changes that never come back through the engine callback."""
        if self._clients <= 0:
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

        for plugin_id in range(self._plugin_count()):
            current = self._internal_values(plugin_id)
            if self._known_internal.get(plugin_id) != current:
                self._known_internal[plugin_id] = current
                self._pending_internal[plugin_id] = current

        graph = self._build_patchbay()
        if graph != self._known_patchbay:
            self._known_patchbay = graph
            self._pending_patchbay = graph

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

    def _apply_internal(self, data):
        try:
            plugin_id = int(data["plugin"])
            key = str(data["key"])
            value = float(data["value"])
        except (KeyError, TypeError, ValueError):
            return
        if not (0 <= plugin_id < self._plugin_count()):
            return
        try:
            if key == "volume":
                self.host.set_volume(plugin_id, max(0.0, value))
            elif key == "drywet":
                self.host.set_drywet(plugin_id, max(0.0, min(1.0, value)))
            elif key == "active":
                self.host.set_active(plugin_id, value >= 0.5)
            else:
                return
        except Exception:
            return
        self._queue_internal(plugin_id)

    def _internal_values(self, plugin_id):
        return {
            "volume": float(self.host.get_internal_parameter_value(plugin_id, PARAMETER_VOLUME)),
            "drywet": float(self.host.get_internal_parameter_value(plugin_id, PARAMETER_DRYWET)),
            "active": bool(self.host.get_internal_parameter_value(plugin_id, PARAMETER_ACTIVE) >= 0.5),
        }

    def _queue_internal(self, plugin_id):
        values = self._internal_values(plugin_id)
        self._known_internal[plugin_id] = values
        self._pending_internal[plugin_id] = values

    # -- patchbay --------------------------------------------------------

    def _patchbay_external(self):
        return bool(getattr(self.host_window, "fExternalPatchbay", False))

    def _mark_patchbay_modified(self, sync_positions=False):
        try:
            mark = getattr(self.host_window, "markProjectModified", None)
            if mark is not None:
                mark()
            manager = getattr(self.host_window, "fSessionManager", None)
            if sync_positions and manager is not None:
                manager.queue_node_position_sync()
        except Exception:
            pass

    def _apply_patchbay_move(self, data):
        try:
            group_id = int(data["group"])
            side = int(data.get("side", 0))
            x = int(round(float(data["x"])))
            y = int(round(float(data["y"])))
        except (KeyError, TypeError, ValueError):
            return
        try:
            from patchcanvas import patchcanvas

            group = next((g for g in patchcanvas.canvas.group_list if g.group_id == group_id), None)
            if group is None:
                return
            widgets = list(group.widgets)
            x1, y1 = int(widgets[0].pos().x()), int(widgets[0].pos().y())
            x2 = y2 = 0
            if group.split and len(widgets) > 1 and widgets[1] is not None:
                x2, y2 = int(widgets[1].pos().x()), int(widgets[1].pos().y())
                if side == 1:
                    x2, y2 = x, y
                else:
                    x1, y1 = x, y
            else:
                x1, y1 = x, y
            self.host.patchbay_set_group_pos(
                self._patchbay_external(), group_id, x1, y1, x2, y2
            )
            # The engine does not always echo positions back, so keep the Qt
            # canvas in step with the browser drag.
            patchcanvas.setGroupPosFull(group_id, x1, y1, x2, y2)
        except Exception:
            return
        self._mark_patchbay_modified(sync_positions=True)

    def _apply_patchbay_connect(self, data):
        try:
            g_out = int(data["out_group"])
            p_out = int(data["out_port"])
            g_in = int(data["in_group"])
            p_in = int(data["in_port"])
        except (KeyError, TypeError, ValueError):
            return
        if g_out == g_in and p_out == p_in:
            return
        try:
            connected = bool(
                self.host.patchbay_connect(
                    self._patchbay_external(), g_out, p_out, g_in, p_in
                )
            )
        except Exception:
            return
        if connected:
            self._mark_patchbay_modified()

    def _apply_patchbay_disconnect(self, data):
        try:
            connection_id = int(data["connection"])
        except (KeyError, TypeError, ValueError):
            return
        try:
            disconnected = bool(
                self.host.patchbay_disconnect(self._patchbay_external(), connection_id)
            )
        except Exception:
            return
        if disconnected:
            self._mark_patchbay_modified()

    def _build_patchbay(self):
        """Snapshot the Qt canvas graph in scene coordinates for the web view."""
        try:
            from patchcanvas import patchcanvas

            canvas = patchcanvas.canvas
            groups = list(canvas.group_list)
            ports = list(canvas.port_list)
            connections = list(canvas.connection_list)
        except Exception:
            return {"boxes": [], "connections": [], "containers": []}

        boxes = []
        side_by_port = {}
        internals = {}
        for group in groups:
            widgets = list(getattr(group, "widgets", []))
            while len(widgets) < 2:
                widgets.append(None)
            split = bool(getattr(group, "split", False))
            group_ports = {0: [], 1: []}
            for port in ports:
                if port.group_id != group.group_id or port.widget is None:
                    continue
                try:
                    parent = port.widget.parentItem()
                except RuntimeError:
                    continue
                side = 1 if (split and parent is widgets[1]) else 0
                group_ports[side].append({
                    "id": int(port.port_id),
                    "name": str(port.port_name),
                    "mode": int(port.port_mode),
                    "type": int(port.port_type),
                })
                side_by_port[(group.group_id, port.port_id)] = side

            plugin_id = int(getattr(group, "plugin_id", -1))
            internal = None
            if plugin_id >= 0:
                internal = internals.get(plugin_id)
                if internal is None:
                    internal = self._known_internal.get(plugin_id)
                    if internal is None:
                        try:
                            internal = self._internal_values(plugin_id)
                        except Exception:
                            internal = None
                    internals[plugin_id] = internal

            color = ""
            for side in (0, 1):
                if side == 1 and not split:
                    continue
                box = widgets[side]
                if box is None:
                    continue
                try:
                    if not box.isVisible():
                        continue
                    rect = box.mapRectToScene(box.boundingRect())
                except RuntimeError:
                    continue
                if side == 0 and color == "":
                    custom = getattr(box, "m_custom_color", None)
                    if custom is not None:
                        try:
                            color = custom.name()
                        except Exception:
                            color = ""
                member = getattr(box, "_canvas_container", None)
                box_container = (
                    "container:%s" % member.m_id if member is not None else ""
                )
                boxes.append({
                    "id": "%d:%d" % (group.group_id, side),
                    "group": int(group.group_id),
                    "side": side,
                    "name": str(group.group_name),
                    "x": round(float(rect.x()), 1),
                    "y": round(float(rect.y()), 1),
                    "w": round(float(rect.width()), 1),
                    "h": round(float(rect.height()), 1),
                    "icon": int(getattr(group, "icon", 0)),
                    "plugin": plugin_id,
                    "internal": internal,
                    "color": color,
                    "container": box_container,
                    "split": split,
                    "ports": group_ports[side],
                })

        edges = []
        for conn in connections:
            out_side = side_by_port.get((conn.group_out_id, conn.port_out_id))
            in_side = side_by_port.get((conn.group_in_id, conn.port_in_id))
            if out_side is None or in_side is None:
                continue
            edges.append({
                "id": int(conn.connection_id),
                "out": "%d:%d" % (conn.group_out_id, out_side),
                "outp": int(conn.port_out_id),
                "in": "%d:%d" % (conn.group_in_id, in_side),
                "inp": int(conn.port_in_id),
            })

        containers = []
        for container in getattr(canvas, "container_list", []):
            try:
                if not container.isVisible():
                    continue
                rect = container.mapRectToScene(container.boundingRect())
                color = ""
                container_color = getattr(container, "m_color", None)
                if container_color is not None:
                    try:
                        color = container_color.name()
                    except Exception:
                        color = ""
                containers.append({
                    "id": "container:%s" % container.m_id,
                    "title": str(container.m_title),
                    "x": round(float(rect.x()), 1),
                    "y": round(float(rect.y()), 1),
                    "w": round(float(rect.width()), 1),
                    "h": round(float(rect.height()), 1),
                    "color": color,
                })
            except Exception:
                continue

        return {"boxes": boxes, "connections": edges, "containers": containers}

    # -- snapshot --------------------------------------------------------

    def _build_snapshot(self):
        self._known = {}
        self._known_internal = {}
        self._poll_keys = []
        plugins = []
        for plugin_id in range(self._plugin_count()):
            info = self.host.get_plugin_info(plugin_id)
            internal = self._internal_values(plugin_id)
            self._known_internal[plugin_id] = internal
            entry = {
                "id": plugin_id,
                "name": info.get("name") or ("Plugin %d" % plugin_id),
                "type": info.get("type", ""),
                "active": internal["active"],
                "internal": internal,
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
