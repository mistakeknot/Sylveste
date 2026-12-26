# Sylveste Architecture

> **Version:** 2.0 | **Last updated:** 2026-12-26

## Four Parts

This follows the target architecture in the [Sylveste vision](sylveste-vision.md) (v6.2) and replaces the earlier "six pillars".

```
┌──────────────────────────────────────────────────────────────┐
│ Where you work                                               │
│ Aleph · Citadel · T3 Code                                    │
└───────┬──────────────────────────────────────▲───────────────┘
        │ goals and decisions                  │ progress and questions
┌───────▼──────────────────────────────────────┴───────────────┐
│ Control and records                                          │
│ Clavain · Beads · Alephcore                                  │
└───────▲┊─────────────────────────────┬────────▲──────────────┘
        ┊┊ planned: results out,       │ tasks  │ receipts
        ┊▼ better routes back          │        │
┌────────────────────────────┐ ┌───────▼────────┴──────────────┐
│ Learning and model choice  │ │ Tools that run the agents     │
│ Elench                     │ │ Claude Code · Codex           │
│ (learning loop planned)    │ │ Antigravity · other hosts     │
└────────────────────────────┘ └───────────────────────────────┘
```

| Part | Components | Works today | Planned |
|------|------------|-------------|---------|
| **Where you work** | Aleph, Citadel, T3 Code | Set goals, answer decision cards, follow progress | Start a job in one app and finish it in another; Aleph as a thin plugin on stock bb |
| **Control and records** | Clavain, Beads, Alephcore | Workflow and review rules, tasks and owners, runs and receipts | One portable work record across clients |
| **Learning and model choice** | Elench | Compares models and review results | Learns from past runs, tests better routes, and proposes changes as pull requests |
| **Tools that run the agents** | Claude Code, Codex, Antigravity and other supported hosts | Run tasks and return receipts | Choose the machine and subscription for each job |

**Names.** Packages keep the names they ship under until a rename ships. Alephcore ships as `intercore`, and its command is `ic`. Elench covers `interrank` (Alephrank) and the successor to Interspect (Alephspect). The layer sections below use the shipped names.

**Interspect is frozen.** Since 24 December 2026 it no longer collects sessions, copies kernel events or proposes routing changes. Stored data, manual corrections and existing exclusions remain.

**Interverse** plugins are the earlier toolset. They remain installable, and only the ones still needed become separate components.

**Autarch** is the repository that contains Citadel and older terminal dashboards. **Skaffen** is a small experimental agent for local models. Neither is one of the four parts.

The four parts say what makes up Sylveste. The three layers below say how the code in this repository depends on itself.

## The Three-Layer Model

```
                        ┌──────────────────────────────┐
                        │         L3: Apps             │
                        │   Autarch (TUI dashboards)   │
                        │                              │
                        │   Reads kernel state (L1)    │
                        │   Sends intents to OS (L2)   │
                        └──────────┬───────────────────┘
                                   │ intents (start-run,
                                   │ advance-run, override-gate,
                                   │ submit-artifact)
                        ┌──────────▼───────────────────┐
                        │         L2: OS               │
                        │   Clavain (agent agency)     │
                        │   + Drivers (plugins)        │
                        │                              │
                        │   Maps domain concepts to    │
                        │   kernel primitives          │
                        │   Dispatches + supervises    │
                        │   agent work                 │
                        └──────────┬───────────────────┘
                                   │ ic CLI calls
                                   │ (runs, gates, events,
                                   │  dispatches, state, locks)
                        ┌──────────▼───────────────────┐
                        │         L1: Kernel           │
                        │   Intercore (Go CLI+SQLite)  │
                        │                              │
                        │   Owns: runs, phases, gates, │
                        │   events, dispatches, state, │
                        │   locks, sentinels, artifacts │
                        │                              │
                        │   Single source of truth     │
                        └──────────────────────────────┘

              ╔══════════════════════════════════════════╗
              ║   Cross-cutting: Interspect (frozen)     ║
              ║   Successor: Elench (planned loop).      ║
              ║   Proposes changes only as PRs.          ║
              ╚══════════════════════════════════════════╝
```

## Layer Ownership

| Layer | Component | Owns | Communicates via |
|-------|-----------|------|------------------|
| L1 Kernel | Intercore | Runs, phases, gates, events, dispatches, state, locks, sentinels, artifacts | CLI (`ic`) commands, exit codes |
| L2 OS | Clavain + Drivers | Workflow semantics, sprint lifecycle, agent supervision, brainstorm-to-ship pipeline | Calls L1 via `ic` CLI; consumes the generic bus plus typed evidence queries while the measurement read model is still converging |
| L3 Apps | Autarch (TUIs) | User-facing dashboards, visualizations | Reads L1 state via `ic` queries; sends intents to L2 |
| Cross-cutting | Interspect (frozen) | Stored evidence, manual corrections and exclusions | No longer consumes L1 events or proposes changes. Its query commands still read stored data. Elench, its successor, is planned to read L1 and propose changes only as pull requests. |
| Cross-cutting | Intermesh | Derived Agent Skills discovery, routing, and relationship resolution | Reads canonical `SKILL.md`/`intermesh.yaml` files through a standalone CLI; emits outcome-neutral receipts for Interspect. Does not write Intercore state. |

## Write-Path Contract

All durable **kernel** state (runs, phases, gates, events, dispatches) flows through L1. Higher layers do not write to the kernel's database directly.

Citadel is separate. It keeps decision cards and picks in its own SQLite store and tells the thread that asked. Beads keeps tasks in its own database. Neither writes to the kernel.

Current-state note: the generic event bus is not yet the full measurement-grade read model. Review payload fidelity, Interspect evidence, and the durable session/bead/run join still require additional surfaces beyond `ic events tail`. See `interspect-event-validity-and-outcome-attribution.md` (internal doc, not in the public tree).

```
  L3 ──intent──▶ L2 ──ic CLI──▶ L1 (SQLite)
                                    │
  Elench ◀┈┈events┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┘ (planned, read-only)
```

**Enforcement roadmap:**
- **v1 (current):** Convention — callers use `ic` commands by agreement.
- **v1.5:** Namespace validation — `ic` validates key prefixes match declared namespaces.
- **v2:** `--caller` flag — audit trail records which component wrote each entry.
- **v3:** Capability tokens (Gridfire) — callers present unforgeable tokens scoped to specific operations, with effects allowlists and resource bounds. See PHILOSOPHY.md § Earned Authority, Security.

## Inter-Layer Communication

| Direction | Mechanism | Example |
|-----------|-----------|---------|
| L2 → L1 | `ic` CLI calls | `ic run advance <id>`, `ic gate check <id>` |
| L1 → L2 | Event bus + typed evidence queries (pull) | `ic events tail <run> --consumer=hook-name`, `ic events list-review`, `ic interspect query` |
| L3 → L2 | Intent protocol | `start-run`, `advance-run`, `override-gate`, `submit-artifact` |
| L3 → L1 | Read-only queries | `ic run status <id> --json`, `ic state get ...` |
| L1 → Elench | Event consumption (planned) | Read-only. Interspect, its predecessor, stopped copying kernel events on 24 December 2026 |
| Hosts → Intermesh | Local CLI + canonical files | Host adapters request top candidates; Intermesh returns paths and emits route receipts without entering the kernel write path |

## Drivers (L2 Extensions)

Drivers are Claude Code plugins that extend the OS layer. They are not a separate architectural layer.

**Core drivers:** interflux (multi-agent review), interpath (artifact generation), interwatch (doc freshness), interlock (multi-agent coordination), intercore (kernel CLI).

See [CLAUDE.md](../CLAUDE.md) for the full module list.

## Sprint Lifecycle

The OS (L2) configures a 10-phase sprint lifecycle across 5 macro-stages:

```
Discover          Design              Build          Ship         Reflect
─────────── ──────────────────── ────────────── ──────────── ────────────
brainstorm → brainstorm-reviewed → planned      → executing → shipping → reflect → done
             strategized           plan-reviewed                          │
                                                                    gate: artifact
                                                                    required
```

The kernel (L1) walks the phase chain, evaluates gates, and records events. The OS defines which phases exist and what they mean. Custom chains are supported for non-sprint workflows.

## Key Invariants

1. **Single-machine through v2.** Local POSIX filesystem, single PID namespace, local SQLite.
2. **No secrets in the kernel.** State validation rejects API keys, tokens, JWTs, PEM keys.
3. **CLI is the contract.** No Go library API in v1. External consumers use `ic` commands.
4. **Events are additive-only.** New event types may be added; existing types never removed without a major version bump.
5. **Single operator.** The threat model assumes a single trusted operator through v2.

## References

- [Intercore Vision](https://github.com/mistakeknot/intercore/blob/main/docs/product/intercore-vision.md) — kernel design and roadmap
- [Clavain Vision](https://github.com/mistakeknot/Clavain/blob/main/docs/clavain-vision.md) — OS layer design and workflow
- [Autarch Vision](https://github.com/mistakeknot/Autarch/blob/main/docs/autarch-vision.md) — apps layer and TUI strategy
- [Sylveste Vision](sylveste-vision.md) — project overview and adoption ladder
- [Compatibility Contract](https://github.com/mistakeknot/intercore/blob/main/COMPATIBILITY.md) — stability guarantees for external consumers
