# Architecture

Clara is one C++ audio host with several frontends. The engine and plugin hosting live in C++; the application shell, all visible UI, project storage, theming, and the control channel are Python.

```
+--------------------------------------------------------------+
|  Frontends (one process each)                                |
|  carla / Carla-rack / carla-patchbay  carla-control (OSC)     |
|                         |                                     |
|  Python GUI (PyQt5/6)   |  Python GUI + liblo                 |
|  host_app.HostWindow    |  osc_control.HostWindowOSC          |
+-------------------------+-------------------------------------+
              | ctypes                         |
+-------------v------------------------------+----------------+
|  libcarla_host (C ABI, source/backend)      |                |
|  CarlaHostImpl -> CarlaEngine -> CarlaPlugin|                |
|  engine threads / plugins / audio           |                |
+---------------------------------------------+----------------+
```

There is no network service in the default build. Everything is in-process, and the only IPC is the local single-instance channel described below.

## Layers

| Layer | Where | Responsibility |
|---|---|---|
| Engine core | `source/backend/CarlaBackend.h`, `source/backend/engine/`, `source/backend/plugin/` | Engine lifecycle, drivers, plugin hosting, parameters, patchbay graph, engine callback opcodes |
| Host C API | `source/backend/CarlaHost.h`, `CarlaHostImpl.hpp`, `CarlaStandalone.cpp` | Stable C ABI over the engine. Everything a frontend can do goes through here |
| ctypes binding | `source/frontend/carla_backend.py` | One Python method per host function; `CarlaHostDLL`, `CarlaHostNull`, `CarlaHostPlugin` |
| Qt bridge | `source/frontend/carla_backend_qt.py` | `CarlaHostSignals`: one pyqtSignal per engine callback opcode; `CarlaHostQtDLL` |
| Main window | `source/frontend/host_app.py` (`HostWindow`) | Composition root: menus, toolbars, rack, canvas glue, project lifecycle, callback slots |
| Window mixins | `window_events.py`, `host_internal.py`, `local_control.py`, `project_menu.py`, `project_session.py`, `plugins_menu.py`, `engine_menu.py`, `canvas_*.py`, `rewire_flow.py`, `app_menus.py` | One concern each, mixed into `HostWindow` |
| Patchbay | `source/frontend/patchbay_view.py`, `canvas_*.py`, `patchcanvas/` | `QGraphicsScene` fork of patchcanvas: nodes, ports, cables, containers, animation, layout |
| Rack and plugin UI | `source/frontend/carla_skin.py`, `plugin_edit.py`, `pluginlist/`, `dialogs/`, `project_dialogs.py` | Rack slots, parameter editors, plugin browser, dialogs |
| Control and IPC | `carla_instance.py`, `clara_instance_core.py`, `local_control.py`, `osc_control.py`, `externalui.py` | Single-instance socket, `claramsg` CLI, OSC frontend, plugin-side UI pipe |
| Persistence | `project_storage.py`, `project_session.py`, `carla_settings.py`, `settings_schema.py` | `.carjp`/`.carxp` projects, autosave, recent files, settings |
| Theming | `source/frontend/styles/` (`engine.py`, `registry.py`, `theme_manager.py`, `base_primitives.qss`) | Token sets, theme definitions, QSS compilation, palette mapping |
| Legacy remote | `source/rest/` | 2018 restbed HTTP/WebSocket prototype. Not in the default build. AGPL because of restbed |
| Build and packaging | `Makefile`, `Makefile.dist.mk`, `builder/`, `bin/`, `aur/`, `nix/`, `.github/workflows/` | Engine and frontend build, AppImage/Flatpak/Nix/pacman packaging |

## Entry points

| Script | Role |
|---|---|
| `source/frontend/carla` | Main GUI (`carla`, `clara`, `claramsg` symlinks). Single-instance server + `msg` CLI |
| `carla-rack` | Same `HostWindow`, rack-focused process mode |
| `carla-patchbay` | Same `HostWindow`, patchbay focused |
| `carla-control` | OSC-controlled frontend (`CarlaHostOSC`, liblo) |
| `carla-plugin` / `carla-plugin-patchbay` | Frontend used when Carla is loaded as a plugin; talks to the host over pipes |
| `carla-rest-frontend` | Legacy REST-client frontend, same era as `source/rest` |
| `externalui.py` | Standalone example/host for external UIs (pipe protocol) |
| `clara msg` / `claramsg` | CLI client for a running instance over the single-instance socket |

## Data flow

Engine to UI:

```
audio/engine thread
  -> C++ engine callback
  -> ctypes EngineCallbackFunc (host_app.engineCallback, runs on engine thread)
  -> pyqtSignal.emit(...) (cross-thread, so Qt queues it)
  -> HostWindow.slot_handle*Callback (GUI thread)
  -> mixin updates: project state, patchcanvas, rack widgets, menus
```

UI to engine: direct method calls on the `host` object (`self.host.add_plugin(...)`, `self.host.connect_ports(...)`), which go through ctypes into `libcarla_host` synchronously on the GUI thread.

Consequence: the GUI thread is the only place that talks to the host, and it is also the thread that owns all widget state. The engine thread never touches widgets; it only emits signals. Any new layer that talks to the host must respect this (see [DECISIONS.md](DECISIONS.md) ADR-002).

## Who owns the truth today

| State | Owner today | Notes |
|---|---|---|
| Plugins, parameters, engine options, ports, connections | `libcarla_host` (C++) | Authoritative |
| Patchbay node positions, containers, zoom, cable style | `patchcanvas.canvas` (Qt scene objects) | UI objects are the storage. `project_storage.py` serializes them |
| Rack row order, slot widgets, visibility | `HostWindow` + `carla_skin` widgets | Rebuilt from host state on demand |
| Project path, dirty flag, autosave | `HostWindow` (`fProjectFilename`, `fHasUnsavedChanges`) | |
| Settings | `QSafeSettings` via `carla_settings.py` + `settings_schema.py` | Applied live by `settings_panel.py` |
| Logs | `carla_logger.py` ring buffer | Exposed through the control channel |
| Control channel clients | `carla_instance.MsgServer` | QLocalServer in the GUI thread |

The patchbay row is the main architectural wart: graph truth lives in the engine, but layout truth lives in Qt objects, and remote clients have no way to read either except through the snapshot helpers already used by `claramsg` (`canvasSnapshot`, `instanceStatus`).

## Control surfaces that already exist

- **Single-instance JSON channel**: newline-delimited JSON over `QLocalServer`, one request per connection, replies capped at 8 MB. Handler is `HostWindow.handleMsgRequest`. Commands: `status`, `save`, `list`, `open`, `events`, `screenshot`, `rack`, `plugin`, `quit`, `settings`, `canvas`, `dialogs`, `dialog`, `replace`, `rewire_status`. See [LOGIC.md](LOGIC.md) section 6.
- **OSC frontend**: `carla-control` runs a second process against the same engine using OSC messages in `osc_control.py`.
- **Plugin pipe**: `externalui.py` and `CarlaHostPlugin` speak a line protocol for plugin-hosted UIs.
- **Legacy REST**: `source/rest` + `carla_backend_qtweb.py`, a full host-API mirror over HTTP and WebSocket. Useful as a design reference only; never part of the shipped default path.

## Threading rules

1. Audio thread: engine only. Never Python, never Qt, never the host API.
2. Engine callback thread: re-emit Qt signals only. No host calls, no state mutation. Anything else must be queued to the GUI thread.
3. GUI thread: all host API calls, all widget access, the single-instance server, settings, project I/O.
4. Any future HTTP/control server: worker threads may parse and serialize, but must marshal host calls and model reads onto the GUI thread (blocking queued invocation is fine, calls take milliseconds).

## Extension points

- **Host API**: `source/backend/CarlaHost.h`. Add a function here only when the engine genuinely needs to expose something new. Then bind it in `carla_backend.py`.
- **Engine events**: `EngineCallbackOpcode` in `source/backend/CarlaBackend.h`. Prefer sending structured ids (plugin id, client id, port id, connection id) so any frontend can use them.
- **Frontend**: `HostWindow` mixins. Add a mixin, not more code in `host_app.py`.
- **Control commands**: `local_control.py` handlers behind `handleMsgRequest`.
- **Theme tokens**: `styles/registry.py` plus `base_primitives.qss`; widget code must read tokens, never literals (`source/tests/test_theme.py` enforces it).

## Known coupling hotspots

These are the places a "thin UI" refactor has to reach, in rough order of pain:

1. `patchbay_view.py` + `canvas_*.py` + `patchcanvas/` read and write scene objects as the model.
2. `host_app.py` holds project, plugin, patchbay and rack state in one class through 80+ direct `self.host.*` calls.
3. `carla_skin.py` builds rack and plugin widgets directly from host queries.
4. `plugin_edit.py` queries parameters and programs directly and owns its own refresh paths.

See [CONTROL_API.md](CONTROL_API.md) and `TODO.md` ("UI Decoupling & Multi-Framework Architecture") for the parked plan to invert this.
