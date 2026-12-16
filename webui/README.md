# Clara web rack (dev harness)

An alternative frontend for the Clara rack and patchbay: Socket.IO client in
Svelte 5, plugin cards for parameters, and an interactive node graph
([Svelte Flow](https://svelteflow.dev)) for the patchbay. Not part of the
shipped build and not a replacement for the Qt UI.

## Run

```bash
# 1. one-time: python deps for the in-host socket server
python3 -m venv --system-site-packages .venv-webui
.venv-webui/bin/pip install python-socketio aiohttp

# 2. start Clara with the control API (from the repo root)
python3 source/frontend/carla --web-control                       # :11111

# 3. start the UI with hot reload
cd webui && pnpm install && pnpm dev                               # :5173
```

Open <http://localhost:5173>. Without the dev server, Clara serves the built
bundle itself at <http://127.0.0.1:11111> (`pnpm build` in `webui/` first).
Any number of browser tabs can connect at once; all of them receive
engine-driven changes and each other's edits.

## Protocol

`socket.io` events, JSON payloads:

| direction | event | payload |
|---|---|---|
| client → host | `rack` | – (request a full snapshot) |
| client → host | `set` | `{plugin, param, value}` |
| client → host | `internal` | `{plugin, key: "volume"\|"drywet"\|"active", value}` |
| client → host | `patchbay` | – (request the graph snapshot) |
| client → host | `patchbay_move` | `{group, side, x, y}` |
| client → host | `patchbay_connect` | `{out_group, out_port, in_group, in_port}` |
| client → host | `patchbay_disconnect` | `{connection}` |
| host → client | `rack` | `{plugins: [{id, name, type, active, internal, params: [{i, name, min, max, def, step, value}]}], maxParams}` |
| host → client | `params` | `[{plugin, param, value}, ...]` (coalesced, ≤30/s) |
| host → client | `internal` | `[{plugin, volume, drywet, active}, ...]` |
| host → client | `patchbay` | `{boxes, connections, containers}` |

`patchbay` boxes carry canvas scene coordinates, perspective ports
(`mode` 1 input / 2 output, `type` 1 audio / 2–3 MIDI / 4 parameter), the
owning `plugin` id and its `internal` values, and `container` (the layout
group the box belongs to, or `""`). `containers` are the Qt layout groups
(`{id, title, x, y, w, h, color}`); the UI ignores their geometry and draws
each frame around the measured browser nodes of its members. The graph is
polled on the GUI thread and only broadcast when it changes.

## Tablet / touch

The layout adapts to `pointer: coarse`: 44 px hit targets, thicker slider
tracks with 30 px thumbs, larger header and search, bigger patchbay nodes and
14 px cable handles. The header **Split** toggle docks the rack and the
patchbay side by side (stacked under 900 px viewport width); drag the divider
to resize, and the state plus ratio persist in `localStorage`.

The rack snapshot caps parameters per plugin (`MAX_PARAMS_PER_PLUGIN` in
`source/frontend/web_control.py`) so a big sfizz/LSP instance does not stall
first paint.
