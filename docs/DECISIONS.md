# Decisions (ADR log)

One entry per structural decision. Newest at the bottom. Numbering never reused. Status values: `Accepted`, `Proposed`, `Parked`, `Rejected`.

Entries marked **inferred** were reconstructed from the code and history rather than recorded at the time. Their date is approximate and they describe current reality, not necessarily the best option.

---

## ADR-001: Python/PyQt frontend over a C host API

- **Status**: Accepted (inherited from upstream Carla, inferred)
- **Context**: The engine is C++ and must be usable as a plugin, a standalone host, and a library. Rewriting the UI in C++ would duplicate upstream work and slow feature work.
- **Decision**: The engine exposes a stable C ABI (`source/backend/CarlaHost.h`). The desktop UI is Python, bound with ctypes (`carla_backend.py`) and wrapped in Qt signals (`carla_backend_qt.py`).
- **Consequences**: Fast UI iteration and easy scripting. Cost: a large ctypes binding to keep in sync, GIL-induced care around callbacks, and a Python runtime to bundle for distribution. Never call the host API from a non-GUI thread.

## ADR-002: Engine events cross into the GUI only as Qt signals

- **Status**: Accepted (inferred)
- **Context**: Engine callbacks fire on engine threads. Qt widgets are not thread-safe.
- **Decision**: `host_app.engineCallback` runs on the engine thread but only re-emits pyqtSignals. Qt queues them to the GUI thread where `HostWindow` slots update state and widgets. No host calls, no widget access, no model mutation in the callback.
- **Consequences**: Safe, simple, and cheap. Anything added to the callback path must stay a pure re-emit. A future control model must be updated from the GUI-thread slots, not from the callback.

## ADR-003: Single instance with a local JSON control socket

- **Status**: Accepted (inferred)
- **Context**: Users launch the app repeatedly; automation needs to talk to a running instance; a full RPC layer did not exist yet.
- **Decision**: One process per instance key. A `QLocalServer` (UNIX socket, `0o600`) in `$XDG_RUNTIME_DIR` handles newline-delimited JSON requests with `HostWindow.handleMsgRequest`. `clara msg` / `claramsg` is the client. A registry directory lists live instances.
- **Consequences**: Cheap, secure-by-default local automation with no network stack. Limitations: request/response only, no push, one request per connection, no schema versioning beyond `v: 1`.

## ADR-004: `.carjp` (JSON) is the primary project format, `.carxp` stays readable

- **Status**: Accepted (inferred)
- **Context**: Upstream uses XML `.carxp`, which is slow to parse/validate and awkward to extend.
- **Decision**: Modern projects are JSON `.carjp` plus `.json`; `.carxp` remains fully supported for reading (and is converted when bridge overrides are needed); `.carxs` remains a state file. Writes are atomic (temp file plus rename).
- **Consequences**: Faster loads, validation, and forward-compatible fields. Two code paths must keep working, and anything that inspects project files must handle both.

## ADR-005: Theme engine owns all colours; literals are a test failure

- **Status**: Accepted
- **Context**: Widget code had scattered literals, light themes broke text contrast, and theme switches were slow.
- **Decision**: Colours come from `styles/registry.py` tokens compiled into `base_primitives.qss` by the theme engine, from the active skin palette, or from Qt palette roles. `source/tests/test_theme.py` rejects literals outside a documented allowlist. Theme switching repolishes top-level windows and restyles rack slots in place.
- **Consequences**: Consistent appearance and working light themes. Cost: every new widget must go through tokens, and a switch must explicitly refresh cached canvas colours.

## ADR-006: Patchbay is an in-tree fork of patchcanvas, layout lives in the scene

- **Status**: Accepted (inferred, upstream-derived)
- **Context**: Upstream patchcanvas provides the node/port/cable scene but Clara needed containers, glow, routing styles, adaptive behaviour and heavy performance work.
- **Decision**: Keep a modified copy under `source/frontend/patchcanvas/` and treat the Qt scene as the source of truth for layout (positions, containers, zoom, cable style). Serialize it through `project_storage.py`; expose a read-only projection via `canvasSnapshot()`.
- **Consequences**: Maximum control over rendering. Cost: the model is Qt objects, which blocks headless and remote frontends, and every scene mutation has to be mirrored by code that reads host state. This is the main target of [CONTROL_API.md](CONTROL_API.md).

## ADR-007: Risky plugin UIs run in a bridge process

- **Status**: Accepted (inferred)
- **Context**: Some plugin UIs crash, deadlock, or fight in-process GL/thread assumptions.
- **Decision**: `host_app.py` decides per plugin whether the UI must be bridged (`force_bridged`, a saved per-plugin map, known problem plugins, in-process UI/GL collisions). Bridge lifecycle is managed by the frontend; project state and custom data are applied after the bridge is up.
- **Consequences**: Stability at the cost of complexity: bridge startup ordering matters, and custom data must be applied before a single `state:restore`.

## ADR-008: Bundle CPython and PyQt for distributed builds

- **Status**: Accepted (inferred from packaging and `TODO.md`)
- **Context**: System Python/PyQt versions vary too much, and the app is expected to run on older distros.
- **Decision**: AppImage and Flatpak bundle CPython plus PyQt6 and the required Qt libraries. Nix and AUR packages build from source against the distro toolchain.
- **Consequences**: Predictable runtime everywhere. Cost: large artifacts, and the bundler (`builder/`) must be maintained alongside the code.

## ADR-009: Ship a patched sfizz until upstream supports raw paths

- **Status**: Accepted (temporary)
- **Context**: Carla's sfizz integration relied on temporary symlinks for `sfzfile`/`tuningfile`, which broke with real projects and sandboxed builds.
- **Decision**: Use a patched `sfizz-ui` branch that stores absolute paths, plus a small compatibility shim, until `sfztools/sfizz-ui#16` lands upstream.
- **Consequences**: Correct instrument restore today. Debt: a vendored patch and a shim to remove once upstream catches up.

## ADR-010: Mutating control commands reuse the UI's own slots

- **Status**: Accepted (inferred)
- **Context**: An automation channel that bypasses the UI would desynchronize dirty state, autosave, and safety prompts.
- **Decision**: `handleMsgRequest` never manipulates the engine behind the UI's back for state-changing operations. It calls the same methods the UI calls (`saveProjectNow`, `showReplaceWithRewire`, `queueControlOpen`, ...). Destructive actions refuse (or require `--force`) when there are unsaved changes.
- **Consequences**: Automation behaves exactly like a human. Cost: some commands must be deferred with `QTimer.singleShot(0, ...)` to let modal dialogs exist.

## ADR-011: The restbed REST/WebSocket server is not part of the shipped path

- **Status**: Rejected (as a product direction)
- **Context**: `source/rest` (2018) mirrors the entire host API over HTTP plus WebSocket, and `carla_backend_qtweb.py` is a client for it.
- **Decision**: Keep the `rest` make target only as a reference. Do not revive or extend it: restbed is AGPL (contaminating the binary), the API is a 1:1 mirror of ~200 host functions (unstable, unreconcilable), and it has no schema, revision, or subscription model.
- **Consequences**: The future remote API is designed from scratch as a small resource model, not extended from this prototype. See [CONTROL_API.md](CONTROL_API.md).

## ADR-012: Ops layer before transport for UI decoupling

- **Status**: Proposed (recorded in root `TODO.md`)
- **Context**: The tempting first step for remote control is "add a socket/WebSocket". That designs the protocol before the operations exist, and leaves the UI untouched.
- **Decision**: Build a UI-agnostic operations layer over the existing graph introspection (`patchcanvas/graph_info.py`, `collect_graph`) first: pure functions for reading and mutating the session. Every frontend (CLI, MCP, in-app scripting, remote UI) is then only a transport over those operations.
- **Consequences**: Each transport is small and testable; the UI can adopt the same operations gradually. Cost: the ops layer must be designed without leaning on Qt, which forces the layout-truth problem (ADR-006) to be solved first.

## ADR-013: Host-authoritative model, scoped revisions, idempotent events

- **Status**: Proposed
- **Context**: Remote or alternative UIs need live state. Naive push-based deltas create reconciliation hell (lost events, reconnects, multiple writers, feedback loops).
- **Decision**: The host process owns one control model. Clients read a snapshot carrying a global monotonic `rev`, then subscribe to scopes from that `rev`. Events carry the full resource (not a diff), so applying them is idempotent. A missing range triggers a resync, not a repair. Clients send commands, never state; the host is the only writer. High-rate telemetry is a separate, lossy stream outside the versioned log.
- **Consequences**: Reconciliation becomes "refetch on gap". No CRDT, no merge logic, no client-side truth. Cost: every event must be reconstructible as a whole resource, and the model must be built outside Qt.
- **Details**: [CONTROL_API.md](CONTROL_API.md)
