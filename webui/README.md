# Clara web rack (dev harness)

A throwaway alternative frontend for the Clara rack: Socket.IO client in
Svelte 5, plain VBox of plugin cards with sliders. Not part of the shipped
build and not a replacement for the Qt UI.

## Run

```bash
# 1. one-time: python deps for the in-host socket server
python3 -m venv --system-site-packages .venv-webui
.venv-webui/bin/pip install python-socketio aiohttp

# 2. start Clara with the control API (from the repo root)
.venv-webui/bin/python source/frontend/carla --web-control        # :8765

# 3. start the UI
cd webui && pnpm install && pnpm dev                               # :5173
```

Open <http://localhost:5173>. Any number of browser tabs can connect at once;
all of them receive engine-driven parameter changes and each other's edits.

## Protocol

`socket.io` events, JSON payloads:

| direction | event | payload |
|---|---|---|
| client → host | `rack` | – (request a full snapshot) |
| client → host | `set` | `{plugin, param, value}` |
| host → client | `rack` | `{plugins: [{id, name, type, active, params: [{i, name, min, max, def, value}]}], maxParams}` |
| host → client | `params` | `[{plugin, param, value}, ...]` (coalesced, ≤30/s) |

The snapshot caps parameters per plugin (`MAX_PARAMS_PER_PLUGIN` in
`source/frontend/web_control.py`) so a big sfizz/LSP instance does not stall
first paint.
