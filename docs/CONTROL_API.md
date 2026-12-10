# Control API: making the UI a thin wrapper

- **Status**: Parked. Design proposed, nothing implemented.
- **Related**: ADR-012 (ops before transport), ADR-013 (host-authoritative model, scoped revisions), ADR-006 (layout lives in the scene, which this plan has to undo), ADR-011 (rest prototype rejected).
- **Goal**: any frontend - the Qt app, a browser patchbay, a tablet rack, a CLI, an agent - talks to one small API and renders state. The host is the only writer. Remote control of one view (patchbay, rack, single plugin) is the normal case, not a special build.

## 1. What "thin wrapper" means

A view has two jobs:

```
render(state_slice)          # no host calls, no Qt scene as storage
emit(intent)                 # no direct mutation of engine or model
```

If a widget needs data, it reads it from its subscribed slice. If it wants a change, it sends a command. Nothing else. The current UI violates both: `host_app.py` has 80+ direct `self.host.*` calls, and `patchcanvas` Qt objects are the only storage for layout.

The Qt app will not become a separate process. It gets an **in-process client** that calls the model directly (no serialization), while remote clients use the same interface over a wire. Same code paths, no dual logic.

## 2. Non-goals

- No CRDT, no operational transform, no multi-writer merge. One writer: the host.
- No 1:1 mirror of `CarlaHost.h` (that is what `source/rest` did, and why it is rejected).
- No WebSocket requirement. SSE is enough for server-to-client, and commands are infrequent HTTP posts.
- No remote DSP/audio. No plugin binary streaming. No arbitrary code execution endpoint.
- No multi-instance aggregation in v1. One process, one `instance_uuid`.

## 3. Layers

```
engine (C++ / ctypes)
   |
   v
ControlModel            pure Python, no Qt widgets, GUI thread only
   |  snapshot(scope, rev?)      commands(intent)
   v
ControlServer           local socket (existing) + HTTP/SSE (new)
   |
   +--> in-process client  --> Qt views (direct calls)
   +--> local client       --> claramsg / scripts
   +--> remote client      --> browser, tablet, other apps
```

Files:

```
source/frontend/control/
  model.py      # state, rev, scopes, event log, command application
  protocol.py   # envelopes, scope parsing, error codes (shared by all transports)
  server.py     # HTTP + SSE, marshals onto the GUI thread
  client.py     # InProcessClient and RemoteClient, one interface
```

The model is imported by `host_app.py`; it must not import `qt_compat`, `patchcanvas`, or any widget module. It may import `carla_backend` constants.

## 4. Model content and scopes

Scopes are independently versioned slices. A client subscribes only to what it renders.

| Scope | Contents | Notes |
|---|---|---|
| `engine` | running, driver, sample rate, buffer size, process/transport mode, DSP load | low rate |
| `transport` | rolling, bpm, time | low rate, telemetry-ish |
| `rack` | ordered list of plugin entries: id, name, type, category, bypass, gain, enabled, meter summary, slot options | one event per plugin entry |
| `patchbay` | nodes, ports, connections | the graph, ids from the engine |
| `patchbay/layout` | node positions, containers, zoom, cable style | UI-ish but shared; a remote patchbay needs it |
| `plugin:<id>` | full plugin record: info, options, programs, state flags | one plugin |
| `plugin:<id>/params` | parameter list with values | coalesced; can be large |
| `project` | path, dirty, autosave, instance | |
| `logs` | ring buffer entries | append-only, capped |
| `stream` | meters, peaks, transient values | **not versioned**, see section 7 |

Rules:

- The model is built from engine callbacks (`host_app` callback slots), **not** from `patchcanvas`. That is the inversion that makes headless/remote UIs possible.
- `patchbay/layout` is populated from the project/canvas at load and updated by layout commands. It is allowed to be UI-shaped, but it must be serializable.
- Scope revisions are derived from one global `rev`: an event at `rev=N` for scope `S` means "scope S changed at N". A client tracks the last `rev` it applied per scope.

## 5. Identity

- `instance_uuid`: generated per process (and per project load, optionally) so a client can tell that a snapshot belongs to the same session it subscribed to.
- Engine ids are reused as-is: `plugin_id`, patchbay `group_id`/`port_id`, `connection_id`, `container_id`. They are already stable within a session and already used by `canvasSnapshot()`.
- **Generation**: the model keeps a monotonically increasing serial per plugin (and per port/connection). Every reference is `(id, generation)`. Plugin ids are reused after removal; without a generation, a client can send a command to the wrong plugin.
- Commands with a stale generation are rejected with `{"code":"stale"}` and the client resyncs. Resource paths embed only ids; the payload carries the generation.

## 6. Protocol

### 6.1 Endpoints

```
GET  /snapshot?scope=patchbay&scope=plugin:12       -> snapshot envelope
POST /command                                       -> command envelope
GET  /events?scope=patchbay&scope=plugin:12&since=N -> text/event-stream
GET  /health                                        -> instance status (cheap)
```

Multiple `scope` parameters are allowed and are equivalent to a union subscription.

### 6.2 Envelopes

Snapshot:

```json
{
  "v": 1,
  "ok": true,
  "instance": "3f0c...",
  "rev": 1042,
  "scopes": {
    "patchbay": { "nodes": [], "ports": [], "connections": [] },
    "plugin:12": { "id": 12, "generation": 3, "name": "ZynAddSubFX", "...": "..." }
  }
}
```

Command:

```json
{ "cmd": "patchbay.connect", "args": { "src": { "node": 5, "port": 2 }, "dst": { "node": 7, "port": 0 } }, "origin": "browser-1" }
```

Reply:

```json
{ "v": 1, "ok": true, "rev": 1043, "data": { "connection": { "id": 88, "...": "..." } } }
```

Error:

```json
{ "v": 1, "ok": false, "rev": 1043, "error": { "code": "stale", "message": "plugin 12 generation 2 != 3" } }
```

The envelope matches the existing `handleMsgRequest` replies (`v`, `ok`, `data`, `error`), so the local channel and HTTP share one shape.

### 6.3 Events

SSE frame:

```
id: 1043
event: set
data: {"path":"patchbay/connection/88","value":{"id":88,"src":{...},"dst":{...}}}
```

Event kinds:

| `op` | Meaning |
|---|---|
| `set` | Replace the resource at `path` with `value` (full resource) |
| `del` | Remove the resource at `path` |
| `bulk_begin` / `bulk_end` | Bracket a large change (project load); clients render once |
| `resync` | Client is too far behind; refetch the snapshot |

Every event carries the full resource. Never diffs. A `set` is idempotent and may be applied out of order within a path (later `rev` wins). No event depends on a previous event having been received.

### 6.4 Commands (v1 surface)

| Command | Args |
|---|---|
| `patchbay.connect` / `patchbay.disconnect` | `src`, `dst` (node + port) |
| `patchbay.move` | `node`, `x`, `y` |
| `patchbay.rename` | `node`, `name` |
| `patchbay.container.add` / `remove` / `move` | container ids and members |
| `rack.add` | `filename`, `label`, `type` |
| `rack.remove` / `rack.move` | `plugin`, `generation`, index |
| `plugin.rename` | `plugin`, `generation`, `name` |
| `plugin.parameter` | `plugin`, `generation`, `index`, `value` |
| `plugin.bypass` / `plugin.gain` / `plugin.enable` | `plugin`, `generation`, value |
| `plugin.preset` / `plugin.program` | `plugin`, `generation`, index |
| `plugin.show_ui` | `plugin`, `generation`, `show` |
| `transport.rolling` / `transport.bpm` | value |
| `project.save` | none |
| `project.open` | `path` |

Anything that opens a modal dialog returns `{"code":"deferred"}` plus a status resource, or is excluded from v1. Do not let a remote client block on a dialog.

## 7. Reconciliation rules (the part that removes the nightmare)

1. **Single writer.** Only the model mutates state. Clients send commands, never state.
2. **Snapshot carries `rev`.** The client records it and subscribes with `since=rev`.
3. **Events are idempotent full resources.** Applying one twice, or applying `set` out of order for the same path, converges.
4. **Per-scope revision tracking.** A rack event does not invalidate a patchbay client. `since` is compared against the scope's revision, not a global one.
5. **Gap means resync.** The server keeps a bounded event log (for example the last 4096 events). If `since` is older than the log, or the instance changed, reply `resync`; the client refetches the snapshot and continues. No repair logic, no diffing, no guessing.
6. **Command replies carry `rev`.** The issuing client (identified by `origin`) may discard events at or below the returned rev for the affected paths, so a slider does not fight its own echo.
7. **Bulk bracket.** Project load sends `bulk_begin`, many `set`s, `bulk_end`. Clients suppress intermediate renders.
8. **Telemetry is not state.** Meters, peaks, per-frame values live in the `stream` scope: no `rev`, no log, latest-value-wins, coalesced at 30-60 Hz. A dropped meter frame is not an error.
9. **Ids can be reused; generations cannot.** Commands against a stale generation fail cleanly instead of hitting the wrong object.
10. **No client-side merge.** If a client edits locally before confirmation, that is its own optimistic UI, discarded on the authoritative event.

This is the entire reconciliation model. It is deliberately boring: one writer, one monotonic counter, whole resources, resync on gap.

## 8. Transport

### 8.1 Local

Extend the existing `MsgServer` in `carla_instance.py`:

- Add `snapshot` (same payload as HTTP) and `subscribe` / `unsubscribe` on the local channel.
- Keep one-request-per-connection for existing commands; subscriptions keep the socket open and stream JSON lines.
- Reuse `handleMsgRequest` for commands so dirty-state and safety behaviour is identical to the UI.

This is the fastest path locally (no HTTP overhead) and the easiest to test with `clara msg`.

### 8.2 HTTP + SSE

- `control/server.py`, `ThreadingHTTPServer` on `127.0.0.1`, port chosen from settings (default off or a fixed one), token required.
- Worker threads parse/serialize only. Host calls and model reads are marshalled to the GUI thread with a blocking `QMetaObject.invokeMethod` (milliseconds). Never call the host from a worker.
- SSE writer threads wait on a `queue.Queue` per subscription; the model pushes from the GUI thread. One queue per client, bounded, drop-oldest for `stream`, never drop `set`/`del`.
- Auth: a random token written to a `0600` file under the runtime dir, sent as `Authorization: Bearer ...`. Bind loopback only; no "remote by default".
- Optional later: a Unix-socket transport for the same HTTP API, if a browser is not involved.

Why not WebSocket: commands are rare, telemetry is one-way, and SSE reconnects and proxying are simpler. Add WebSocket only if a client must push high-rate input, which is not a UI need.

### 8.3 Why not `source/rest`

It mirrors the whole host API (unstable, no resources, no revisions), needs restbed (AGPL), and assumes the old `carla_backend_qtweb` client. It is a useful reference for "what does a remote session need", not a base.

## 9. Threading and performance

- Model lives on the GUI thread. Engine callback slots update it; nothing else does.
- HTTP worker threads never touch the model directly.
- Event fan-out: build the JSON payload once per event, enqueue the serialized string to subscribers.
- Coalesce `set` events per path within a short window (for example 16 ms) for parameter and layout floods. Always coalesce; never reorder two paths that depend on each other (avoid such dependencies instead).
- `plugin:<id>/params` can be thousands of values. Send it as one resource on subscribe, then coalesce per parameter (`plugin:<id>/param:<index>`).
- `stream` at 30-60 Hz, not per audio block.

## 10. Security

- Loopback bind, token file `0600`, token required even on localhost.
- No arbitrary method dispatch: a fixed command table, explicit argument validation, integer ids only.
- Destructive operations (`rack.remove`, `project.open`, `patchbay.disconnect` of many) may require `confirm` or be denied when dirty, matching the UI.
- Log control requests with `origin` and `rev` so actions can be attributed.
- No plugin file paths from remote clients in v1 beyond `rack.add` filename, validated against the scanner.

## 11. Migrating the Qt UI

Do it view by view, leaving the app working between steps.

1. `control/model.py` is fed from the existing callback slots. Add a debug command `model.snapshot` and compare it with `canvasSnapshot()`/`instanceStatus()` in a test. No widgets change.
2. Patchbay view: subscribe to `patchbay` and `patchbay/layout`, render from the model, send commands on drag/connect/rename. `patchcanvas` becomes a pure renderer plus input handling. This is the big one (positions, containers, project load).
3. Rack: `carla_skin` slots render from `rack`; actions become commands.
4. Plugin editor: subscribe to `plugin:<id>` and `plugin:<id>/params`.
5. Remove direct `self.host.*` reads from views. `host_app.py` keeps menus, window glue, project lifecycle, and settings; it stops being a state cache.
6. Once the Qt patchbay reads the model, the remote patchbay page becomes a small client of the same API.

## 12. Milestones

**M0 - Model and snapshot (no transport change).**
`control/model.py` fed from callback slots, `snapshot(scope)`, global `rev`, event log in memory. Headless tests with synthetic callback sequences (add, rename, remove, id reuse). Acceptance: snapshot for `patchbay` and `rack` matches `canvasSnapshot()`/host queries on a test project, and an id reused after removal yields a new generation.

**M1 - Local protocol.**
`snapshot` and `subscribe` in `handleMsgRequest`, plus `clara msg watch --scope patchbay`. Acceptance: a scripted client sees a `disconnect` event and recovers from a forced gap via `resync`.

**M2 - HTTP + SSE.**
`control/server.py` behind a setting, token auth, `GET /snapshot`, `POST /command`, `GET /events`. Acceptance: `curl` can snapshot and a browser page can log live events.

**M3 - Remote patchbay.**
Standalone HTML page: nodes, cables, drag, connect/disconnect, layout. Acceptance: a second window controls the real patchbay with sub-100 ms feedback on loopback and survives a reload via snapshot + `since`.

**M4 - Qt patchbay migrated.**
`patchbay_view.py` and `canvas_*.py` render from the model. Acceptance: existing UI tests and manual patchbay checklist pass; no direct host reads remain in the patchbay path.

**M5 - Rack and plugin scopes.**
Remote rack page, `plugin:<id>/params` with coalescing, generation checks. Acceptance: toggling bypass on the remote page updates the Qt rack and the canvas LED state, and vice versa.

**M6 - Qt rack and plugin editor migrated, telemetry stream.**
Acceptance: views are `render(state)` plus commands; a grep for `self.host.` in view modules returns only the client/model boundary.

## 13. Tests

- Model: synthetic callback sequences, assert snapshot and event log. Include removal, rename, id reuse, project load bulk.
- Protocol: real socket test for the local channel; `http.client` test for snapshot/command/SSE framing, resync, and token rejection.
- Property test: applying the event log to an empty state equals the snapshot at the same `rev`.
- Regression: the Qt UI's existing tests (`test_rack_layout.py`, `test_theme.py`, `ui_smoke.py`) must stay green through M4-M6.

## 14. Risks and open questions

- **Biggest risk**: the Qt patchbay migration. It has the most hidden state (positions, containers, drag, selection, cable routing). Budget for it, do not sandwich it inside a release.
- Where does `patchbay/layout` truth live after the migration? Proposal: the model, with the project serializer reading it. The scene stops being storage.
- Should the model survive engine restart? Proposal: yes for layout, no for plugin records; engine restart bumps the instance/project generation.
- Parameter flooding needs measurement on a real project (25+ plugins) before M5.
- Multi-window local UI: same process, `InProcessClient`, no socket. Confirm that a second `QGraphicsView` on the same model does not fight over selection state.
- Do we expose the API to the network at all? Default no. A future explicit `--control-bind 0.0.0.0` with TLS is out of scope for v1.
