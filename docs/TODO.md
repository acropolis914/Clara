# Docs-level TODO

The canonical task list is root [../TODO.md](../TODO.md). This file only explains the convention and the near-term queue, so the two do not drift.

## Convention

- One list only: root `TODO.md`, grouped by area, tagged `[Diff: 1-3]`, `[ ]`/`[x]`.
- A task that needs design discussion gets a plan in [PLANS.md](PLANS.md) and a single line in the root list.
- A task that is only an idea stays in [IDEAS.md](IDEAS.md) and does not enter the root list.
- When a task is finished, tick it in the root list and record anything structural in [DECISIONS.md](DECISIONS.md) or [LOGIC.md](LOGIC.md). Update `CHANGELOG.md` for user-visible changes, as `AGENTS.md` requires.

## Near-term queue

Ordered, smallest useful first. Each item maps to a root `TODO.md` entry.

1. **Ops layer skeleton** (P-2 M0): pure functions over `patchcanvas/graph_info.collect_graph` and the host API, no Qt widgets, unit tested. Root list: "Control Interface" first item.
2. **Control model + snapshot** (P-1 M0): `control/model.py` in the host process, fed from the GUI-thread callback slots, with a `rev` counter and `snapshot(scope)`. Root list: "UI Decoupling" first two items. Parked until the next feature window.
3. **`snapshot`/`subscribe` on the local channel** (P-1 M1): extend `handleMsgRequest`; prove with `clara msg`.
4. Everything below that is parked. Do not start M2+ before M0/M1 land.

## Docs backlog

- Keep [ARCHITECTURE.md](ARCHITECTURE.md) in step with new mixins and entry points.
- Add an ADR whenever a protocol, format, dependency, or threading rule changes.
- Add a `LOGIC.md` section for any new flow with more than two moving parts (for example, once the control model exists, add "engine callback to model to client").
- Move resolved ideas out of [IDEAS.md](IDEAS.md); do not let it become a second TODO list.
