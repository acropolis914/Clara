# Clara documentation

Clara is a fork of [Carla](https://github.com/falkTX/Carla): a C++ audio host engine with a Python/PyQt frontend. This folder holds everything that is not code: how the system is built, why it is built that way, what is planned, and what has been parked.

## Index

| Document | Answers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | What are the parts, where do they live, who owns what, how do they talk to each other |
| [LOGIC.md](LOGIC.md) | How the main runtime flows work, step by step (startup, project load, patchbay sync, theme switch, control requests) |
| [DECISIONS.md](DECISIONS.md) | Why things are the way they are. Numbered ADRs, including proposed and rejected ones |
| [PLANS.md](PLANS.md) | What we intend to build, with status and milestones |
| [IDEAS.md](IDEAS.md) | Untriaged ideas. Not promises |
| [TODO.md](TODO.md) | Docs-level next steps and the map into the real task list |
| [CONTROL_API.md](CONTROL_API.md) | Design for a host-authoritative control API so the UI (any UI) becomes a thin client. Parked plan |
| [DYNAMIC_RACK_SPEC.md](DYNAMIC_RACK_SPEC.md) | Rack slot visual behaviour and breakpoints |

The canonical task list stays in the repository root: [../TODO.md](../TODO.md). `docs/TODO.md` only explains the convention and the near-term queue, it does not duplicate it.

## Conventions

- **Task list**: root `TODO.md`, grouped by area, every item tagged `[Diff: 1-3]`. Do not fork it.
- **Ideas**: `docs/IDEAS.md` first. Ideas move to `TODO.md` only after someone decided to do them.
- **Plans**: `docs/PLANS.md`. A plan that starts being implemented gets a status line and a milestone list. A finished plan is folded into `ARCHITECTURE.md`/`LOGIC.md` and deleted, not left to rot.
- **Decisions**: `docs/DECISIONS.md`. Any change to structure, protocol, storage format, dependency policy, or threading goes in as an ADR with a number, including the ones we rejected.
- **Diagrams**: ASCII in fenced blocks. Keep them small enough to edit in a text editor.
- **Style**: plain ASCII punctuation (no em/en dashes), code paths in backticks, tables over long prose.
- **Honesty**: if something is inferred from code rather than stated, say so. Do not present guesses as facts, especially about parameters, defaults, and upstream behaviour.

## Status legend

| Status | Meaning |
|---|---|
| Proposed | Written down, not agreed or not started |
| Accepted | Agreed and current reality |
| In progress | Being implemented |
| Parked | Deliberately not being worked on; kept for reference |
| Rejected | Considered and dropped, with the reason recorded |

## Where to start reading

1. `ARCHITECTURE.md` for the map.
2. `LOGIC.md` for the flow you are about to touch.
3. `DECISIONS.md` before proposing a redesign, so you know what was already rejected.
