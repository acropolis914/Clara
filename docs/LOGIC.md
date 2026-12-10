# Logic: how the main flows work

Runtime sequences, in the order a reader usually needs them. Each section names the files that own the flow. For the static map see [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Process startup and single instance

`source/frontend/carla`:

1. Parse CLI. `claramsg`/`clara msg` short-circuits into the client before the GUI argument parser runs.
2. Compute instance key and paths via `clara_instance_core.instance_paths()`: lock file and socket in `$XDG_RUNTIME_DIR` (`clara-<key>.lock`, `clara-<key>.sock`), registry entries in `$XDG_RUNTIME_DIR/clara-instances/`.
3. If another live instance owns the socket, forward the request to it (`forward_to_primary`), optionally opening a project, and exit.
4. Otherwise take the `InstanceLock`, create `MsgServer`, start listening, and register the instance.
5. Build the GUI with `initHost`, `loadHostSettings`, `HostWindow(...)`.
6. Hand the server the real handler: `_server.handler = gui.handleMsgRequest`.

The socket is created with user-only permissions (`0o600` on non-Windows). If the app is started headless (`gCarla.nogui`), the lock is skipped.

## 2. Engine callbacks into the UI

`source/backend/CarlaBackend.h` defines the opcodes. `host_app.engineCallback` is the ctypes callback installed in `initHost`:

1. Engine thread calls it.
2. It converts `valueStr` and re-emits the matching `host.<Opcode>Callback` pyqtSignal.
3. Qt queues the emit to the GUI thread because the receiver lives there.
4. `HostWindow` slots (`slot_handlePluginAddedCallback`, `slot_handlePatchbayConnectionAddedCallback`, ...) update project state and widgets.

Rules: no host calls and no widget access in `engineCallback` itself. `ENGINE_CALLBACK_IDLE` is the engine asking to be serviced; `ENGINE_CALLBACK_UPDATE` means "repaint what you have".

## 3. Project load

`HostWindow.loadProjectNow` / `loadProject` in `host_app.py`, formats in `project_storage.py`:

1. Increment `fLoadGeneration` so stale delayed work cannot touch this load.
2. Show/hide the loading dialog, set `fIsProjectLoading`.
3. `_prepareCanvasForLoad` pre-creates canvas shells for clients that the engine will enumerate, so external clients land in the right node instead of creating duplicates.
4. Start the engine if it is not running.
5. Pick project format by extension: `.carjp`/`.json` (modern, validated) or `.carxp` (legacy XML). `.carxs` is a state file, not a project.
6. The engine parses `.carjp` itself. XML projects and bridge overrides are converted to a temporary JSON/XML path first.
7. Custom data per plugin is applied as a batch, then one `state:restore` per bridged plugin (ordering matters, see the sfizz fix in `CHANGELOG.md`).
8. Canvas positions: modern projects carry them in the project. Old XML projects keep a sidecar file.
9. Finalize: clear `fIsProjectLoading`, reset dirty state, restore window title, refresh rack and canvas, emit completion.

Any failure keeps the previous project state rather than half-applying the new one.

## 4. Project save, autosave, dirty tracking

`project_session.py` plus `project_storage.ProjectStorageManager`:

- Any mutating action sets `fHasUnsavedChanges` and updates the status indicator.
- Save serializes engine state plus UI state (canvas positions, containers, view) through the matching handler.
- Writes are atomic: temp file plus rename.
- Autosave runs on a timer to `.autosaves/`, never overwrites the user file.
- On quit with dirty state, the close path asks Yes/No/Cancel; `claramsg quit` refuses unless `--force`.
- Crash recovery can load the autosave while keeping the original project name.

## 5. Patchbay synchronization

Engine to canvas:

1. `slot_handlePatchbayClientAddedCallback`, `...PortAdded...`, `...ConnectionAdded...`, `...Renamed...`, `...DataChanged...`, `...PositionChanged...` in `host_app.py`.
2. Each calls the matching `patchcanvas` API (`canvas.add_group`, `add_port`, `connect_ports`, ...).
3. The canvas scene creates Qt items; layout, cable routing and animation live in `patchcanvas/`.
4. Repaints are driven by a canvas timer and the viewport filter; OpenGL is preferred, software rendering is the fallback.

Canvas to engine: user actions in `canvas_callbacks.py` / `canvas_viewport.py` call `self.host.connect_ports`, `disconnect_ports`, `set_patchbay_client_position`, and so on, then the engine callback confirms the change.

Layout truth is the Qt scene. `canvasSnapshot()` in `host_app.py` is the read-only projection used by the GPU/screenshot tooling and by `claramsg list`.

## 6. Control channel request lifecycle

`carla_instance.MsgServer` + `local_control.ControlMixin`:

1. Client connects to the QLocalSocket and sends one JSON line (`build_request`/`encode_request` in `clara_instance_core.py`).
2. `MsgServer` buffers until newline, rejects payloads over the cap, decodes, and dispatches.
3. `cmd == "show"` is handled directly (returns OK, raises the window on the next event-loop turn).
4. Everything else goes to `handleMsgRequest`, which calls the specific `msg*` method (`msgCanvas`, `msgRack`, `msgPlugin`, `msgSettings`, `msgScreenshot`, `msgEvents`, ...).
5. The reply is JSON (`build_reply`/`encode_reply`), capped at 8 MB, written, and the socket is closed on a short timer so the UI never blocks.
6. Mutating commands go through the same slots the UI uses, so dirty tracking, undo-ish behaviour and safety checks stay intact.

This channel is the current extension point for automation. It returns snapshots but has no push/stream: a client that wants changes must poll.

## 7. OSC remote control

`carla-control` creates `CarlaHostOSC` (a `CarlaHost` implementation over liblo) and `HostWindowOSC`. The engine in the main process is controlled by OSC messages; `osc_control.py` maps them to host calls and back. It is a live control surface, not a state-sync protocol: there is no snapshot or reconciliation, and it assumes a cooperating local setup.

## 8. Plugin add and bridging

`plugins_menu.py` / plugin list -> `host.add_plugin` -> `ENGINE_CALLBACK_PLUGIN_ADDED`.

Before loading, `host_app.py` decides whether the plugin UI must live in a bridge process (`force_bridged`, saved per-plugin map, known problem plugins, in-process GL/UI collisions). Bridged plugins get their own process; the frontend talks to them over pipes. Project storage re-applies custom data and state after the bridge is up.

## 9. Rack and canvas stay in sync

- Selection: canvas selection updates the rack row and vice versa.
- Scroll: mini rack and patchbay scroll positions are mirrored by `MiniCanvasMixin`.
- Colour/bypass/power: a change on either side goes through the host, and the resulting callback updates both.
- Rack rows are built by `carla_skin.py`; the adaptive layout breakpoints are specified in [DYNAMIC_RACK_SPEC.md](DYNAMIC_RACK_SPEC.md).

## 10. Theme switch

1. `styles/registry.py` defines theme ids and token sets; unknown ids fall back to a known theme.
2. `theme_manager.apply_theme` compiles `base_primitives.qss` with the active tokens and sets the application palette via `build_palette`.
3. Top-level windows are repolished, then rack slots restyle in place using a rebuild token so a rapid sequence of switches cannot apply an outdated style pass.
4. `patchcanvas` icons/colors are refreshed; canvas items cache colours, so the refresh must reach the scene explicitly.
5. `source/tests/test_theme.py` fails the build if widget code introduces literal colours outside the allowed exceptions.

## 11. Settings

`settings_schema.py` describes every option (key, type, default, scope, apply behaviour). `settings_panel.py` renders it and applies changes live where the schema says so; `carla_settings.py` persists through `QSafeSettings`. Paths, theme, patchbay rendering, rack behaviour and logging all come through this one schema, which is also why the control channel can drive settings by field id.

## 12. Logging and diagnostics

`carla_logger.py` wraps Python logging: ring buffer for the UI, Rich console output, tag whitelist/blacklist, CLI flags, and a stderr tee used by early startup diagnostics. The control channel exposes the ring buffer (`events`), the status bar shows recent activity, and `scripts/ui_smoke.py` is the end-to-end check.
