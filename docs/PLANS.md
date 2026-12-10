# Plans

Plans live here while they are ideas or work in progress. When a plan is finished, fold what matters into [ARCHITECTURE.md](ARCHITECTURE.md) or [LOGIC.md](LOGIC.md) and delete it. The actionable task list stays in root [../TODO.md](../TODO.md).

## Template

```
### P-n: Title
- Status: Proposed | In progress | Parked | Done
- Why: one paragraph, the user problem
- Scope: what is in, and explicitly what is out
- Milestones: M0..Mn with a verifiable acceptance criterion each
- Risks: what could make this fail
- Links: ADRs, code
```

## P-1: Control API and a thin UI

- **Status**: Parked (design proposed, no implementation)
- **Why**: The UI currently *is* the model. Alternative frontends (remote patchbay, rack on a tablet, scripting, MCP) cannot attach without duplicating or scraping Qt state, and a remote UI would have to solve state reconciliation from scratch.
- **Scope in**: One UI-agnostic control/ops layer in the host process; snapshot plus scoped event stream; command intents for the operations a UI actually needs; in-process and remote clients with the same interface; a read-only/remote patchbay proof of concept. Qt UI migrated view by view.
- **Scope out**: CRDT or multi-writer merge, WebSocket duplex by default, mirroring the whole `CarlaHost.h`, reviving `source/rest`, remote DSP control, multi-instance aggregation.
- **Milestones**: M0 model + snapshot (headless) -> M1 `snapshot`/`subscribe` on the existing local channel -> M2 HTTP + SSE -> M3 remote patchbay page -> M4 Qt patchbay migrated -> M5 rack and plugin scopes -> M6 Qt rack/plugin migrated.
- **Acceptance for M0**: a headless test feeds synthetic engine callback sequences into the model and asserts the snapshot for `patchbay` and `rack`, including a deletion and an id reuse.
- **Risks**: The Qt migration is the bulk of the effort and is easy to stall half-done; scene-as-model (ADR-006) must be broken first; event storms from automation; stale ids after plugin removal.
- **Links**: [CONTROL_API.md](CONTROL_API.md), ADR-012, ADR-013, root `TODO.md` sections "Control Interface" and "UI Decoupling".

## P-2: Scriptable ops layer (pre-work for P-1)

- **Status**: Proposed (already listed in root `TODO.md`)
- **Why**: P-1 depends on operations existing as plain functions. Doing this first means the transport layer never becomes the design driver.
- **Scope**: Pure functions over `collect_graph` for reads and mutations: list nodes/connections, move, connect, disconnect, arrange, line style, node info. Callable from Python with no Qt widgets required at the call site (graph introspection already avoids the scene where possible).
- **Milestones**: M0 functions plus tests -> M1 CLI (`claractl`) over the existing local socket -> M2 use them from the UI where practical.
- **Risks**: Layout truth (ADR-006). Some operations still need the scene during the transition.

## P-3: A/B quick audition of routing and bypass states

- **Status**: Proposed (root `TODO.md`, rack section)
- **Why**: Users want to compare two chains without saving two projects.
- **Scope**: Capture the current graph (connections, bypass, gains) into A and B slots; switch with a hotkey; clearly show which slot is active. Uses the ops layer, not project files.
- **Risks**: What exactly belongs in a snapshot has to be defined, or the feature surprises people. Do it after P-1 so the capture is a model snapshot, not a bespoke serializer.

## P-4: 1.3.0 hardening freeze

- **Status**: In progress (started 2026-12-11, exits 2026-12-25)
- **Why**: v1.2.x added polish faster than it was verified: 39 commits in v1.2.1 and 192 in v1.2.0, all UI-facing. Nothing yet proves the shipped artifacts hold on a user machine, and open defects plus repo debris are piling up.
- **Scope in**: bug fixes, tests, docs, packaging verification. Anything user-visible and new goes to [IDEAS.md](IDEAS.md) and waits. Root list, open defects only (see `TODO.md`).
- **Scope out**: every new feature, including P-1/P-2 (control API) and all `[ ]` feat entries in root `TODO.md`.
- **Milestones**:
  - M0: repo clean - goal tags deleted, stray docs committed, `TODO.md`/`README.md` committed.
  - M1: the three open defects closed: cable gradients on focus change, the bridged LV2 custom-state regression test, and a written attribution for the high-CPU report.
  - M2: test suite green against the built AppImage and Flatpak, not just the dev tree.
  - M3: one end-to-end smoke on a 20+ plugin project: load, save, reload, autosave recovery, theme switch, xrun report.
  - M4: `releases.json` + `CHANGELOG.md` cut for 1.3.0.
- **Risks**: Feels unproductive because nothing visible ships, so the freeze erodes. Hold the exit date. If a real regression lands mid-freeze, it still ships - that is not scope creep.
- **Links**: root `TODO.md` open items, [DECISIONS.md](DECISIONS.md) ADR-001..013.

## Completed reference

- **Dynamic adaptive rack slots**: implemented; the behaviour contract is [DYNAMIC_RACK_SPEC.md](DYNAMIC_RACK_SPEC.md).
- **Single-instance control channel and `claramsg`**: implemented; see [LOGIC.md](LOGIC.md) section 6.
