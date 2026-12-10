# Ideas

Untriaged. Nothing here is promised, estimated, or agreed. An idea graduates to [PLANS.md](PLANS.md) or root [../TODO.md](../TODO.md) when someone decides to do it, and gets deleted when it is clearly dead.

## Frontends

- Remote patchbay in a browser: pan/zoom, drag nodes, connect/disconnect, live state. The smallest proof that the control API works.
- Remote rack only (tablet on a mic stand): power, bypass, gain, meters, preset cycling. No patchbay.
- Single-plugin remote view for one plugin id, for a performer who only needs their synth.
- Second local window that renders the same session (same process, in-process client), useful as a big-meter view on another monitor.
- MCP or agent-facing wrapper over the ops layer so an assistant can inspect and rearrange a session.
- In-app scripting tab with a friendly facade object injected into globals, no imports.
- TUI client over the local socket for headless boxes.

## Control and state

- Event log visible in the UI: what changed, when, which client caused it. Cheap debugging for the control API.
- Per-client presence and cursor/selection sharing between a local and a remote UI (who is dragging what).
- Undo history at the model level, so undo works across frontends and not just inside widgets.
- Optimistic command replies with an explicit `rev`, so the issuing client can drop its own echo.
- Session diff: compare two project files or two snapshots field by field.

## Audio and routing

- A/B quick audition of chain states (already a plan).
- Named routing scenes ("live", "studio") switching connections and bypass in one shot.
- Snapshot of a single node's neighbourhood (its ports and immediate connections) for remote display.
- Cable load colouring from measured DSP cost rather than peak level.
- Per-connection latency compensation hints when chaining external gear.

## UI

- Plugin notes and per-project notes with Markdown rendering.
- Global command palette (jump to plugin, node, setting, connection).
- Compact performance view: a chosen subset of parameters across plugins on one page.
- Rack slot "pinned" parameters that survive a plugin reload (persisted by parameter index and port symbol, not name).
- Accessibility pass: keyboard navigation on the canvas, readable focus states, screen-reader labels for the rack.

## Platform and packaging

- Flatpak portal integration for plugin scanning sandboxes.
- PipeWire-native driver option with explicit device selection.
- WASM build of a read-only remote patchbay for documentation and demos.
- Crash-recovery bundle: last autosave plus a short log excerpt in one file to attach to a bug report.

## Tooling and tests

- Golden-image or geometry snapshot tests for the rack breakpoints, beyond the current layout tests.
- Property-style test for the control model: random callback sequences always produce a snapshot equal to a rebuilt one.
- CI job that runs the control protocol against a headless instance and a synthetic client.
