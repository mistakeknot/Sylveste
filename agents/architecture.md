# Architecture

## Overview

Sylveste is the physical monorepo for the open-source autonomous software development agency platform. Sylveste has four parts: where you work, control and records, learning and model choice, and the tools that run the agents. [docs/architecture.md](../docs/architecture.md) describes them and what is still planned. This page covers the code: **Intercore** (`/core`) the orchestration kernel, now called Alephcore; **Clavain** (`/os/Clavain`) the agent OS and reference agency; **Autarch** (`/apps`) which contains Citadel and older terminal dashboards; **Interverse** (`/interverse`) the earlier plugin toolset; **Skaffen** (`/os/Skaffen`) a small experimental agent for local models; and `sdk/` for shared libraries (interbase). Each module keeps its own `.git` as a nested independent repo. The root `Sylveste/` also has a `.git` for the monorepo skeleton (scripts, docs, CLAUDE.md). Git operations apply to the nearest `.git`; verify with `git rev-parse --show-toplevel`.

## Glossary

| Term | Meaning |
|------|---------|
| **Part** | One of the 4 parts of Sylveste: Where you work, Control and records, Learning and model choice, Tools that run the agents. Replaces the earlier "six pillars". Use "layer" (L1/L2/L3) for architectural dependency. |
| **Alephcore** | The new name for Intercore. The package, the `ic` command and the `core/intercore/` directory keep their shipped names until a rename ships. |
| **Elench** | The learning and model-choice part. Covers `interrank` and the successor to Interspect. Compares models and review results today; the learning loop is planned. |
| **Layer** | Architectural dependency level: L1 (Kernel/Intercore), L2 (OS/Clavain + Drivers/Interverse), L3 (Apps/Autarch). Interspect is cross-cutting. |
| **Beads** | File-based issue tracker (`bd` CLI). Each project can have a `.beads/` database. All active tracking is at Sylveste root. |
| **Plugin** | A Claude Code extension (skills, commands, hooks, agents, MCP servers) installed from the marketplace. |
| **MCP** | Model Context Protocol — enables plugins to expose tools as server processes that Claude Code calls directly. |
| **Driver** | A companion plugin (part of the Interverse toolset) that extends Clavain with one capability. Also called "companion plugin." |
| **Marketplace** | The `interagency-marketplace` registry at `core/marketplace/` — JSON catalog of all published plugins. |
| **Skaffen** | Small experimental agent for local models — standalone Go binary with an OODARC agent loop and TUI (via masaq). L2, peers with Clavain. Not one of the four parts. |
| **Interspect** | Frozen since 24 December 2026: it no longer collects sessions, copies kernel events or proposes routing changes. Stored data, manual corrections and existing exclusions remain. Cross-cutting (not a layer). Elench is its successor. Current measurement caveats are documented in `interspect-event-validity-and-outcome-attribution.md` (internal doc, not in the public tree). |

## Directory Layout

Each subproject has its own CLAUDE.md and AGENTS.md — read those before editing. Use `ls apps/ core/ interverse/ os/ sdk/` to discover modules.

| Path | Project | Notes |
|------|--------|-------|
| `apps/Autarch/` | Autarch | TUI interfaces (Bigend, Gurgeh, Coldwine, Pollard) |
| `apps/Intercom/` | Autarch | Multi-runtime AI assistant (Claude, Gemini, Codex) |
| `os/Clavain/` | Clavain | Autonomous software agency (L2 OS) |
| `os/Skaffen/` | Skaffen | Sovereign agent runtime (L2 OS) |
| `os/Zaka/` | Zaka | Universal CLI agent driver — tmux steering (L2 OS) |
| `os/Alwe/` | Alwe | Universal agent observation layer — CASS + MCP (L2 OS) |
| `os/Ockham/` | Ockham | Factory governor — intent, authority, anomaly, dispatch (L2 OS) |
| `os/Sonnerie/` | Sonnerie | Token-free GitHub watcher — routes PR and issue events to the owning BB thread |
| `core/intercore/` | Intercore | Orchestration kernel — Go CLI `ic` (L1) |
| `core/intermute/` | Intercore | Multi-agent coordination service (Go) |
| `core/marketplace/` | Intercore | Plugin marketplace registry |
| `core/agent-rig/` | Intercore | Agent rig configuration (TypeScript/Node) |
| `core/interband/` | Intercore | Sideband communication protocol (Go) |
| `core/interbench/` | Intercore | Plugin benchmarking harness (Go) |
| `interverse/` | Interverse | Companion plugins — each has own docs; count plugin manifests with `find interverse -maxdepth 3 -path '*/.claude-plugin/plugin.json' \| wc -l` |
| `sdk/interbase/` | — | Shared integration SDK (Bash/Go/Python) |
| `masaq/` | — | Shared Bubble Tea component library (Go) — themes, keys, viewport, priompt |
| `docs/` | — | Platform-level docs only (brainstorms, research, solutions) |

> **Docs convention:** `Sylveste/docs/` is for platform-level work only. Each subproject keeps its own docs.
> **Artifact naming:** See [`CONVENTIONS.md`](../CONVENTIONS.md) for canonical paths.

## Key Dependency Chains

```
Clavain (L2) → interlock → intermute (L1)    # file coordination
Clavain (L2) → interflux → intersearch        # multi-agent review
Clavain (L2) → interwatch → interpath/interdoc # doc freshness → generator dispatch
interdeep → interflux                          # deep research extraction + search
Clavain (L2) → intertrust                     # agent trust scoring
interpulse → interband → interline/intermem   # context pressure → statusline/memory
Clavain (L2) → interphase                     # phase tracking, gates, discovery
Skaffen (L2) → masaq                          # TUI components, themes
Skaffen (L2) → intercore (L1)                 # provider/tool system via Intercore bridge
Skaffen (L2) → Zaka (L2)                      # tmux agent steering
Skaffen (L2) → Alwe (L2)                      # CASS observation
Zaka (L2) + Alwe (L2) = Zakalwe               # two halves: steer + observe
Ockham (L2) → Clavain dispatch scoring          # intent → dispatch weights
Ockham (L2) → Alwe                              # anomaly detection queries
Meadowsyn (L3) → Ockham (L2)                   # UI → governor
interlab → interlock                           # delta sharing — mutation broadcast across sessions
```

Standalone plugins (no cross-deps): intercheck, intercraft, interdev, interhelm, interknow, interlearn, interleave, interlens, intermap, intermix, intermonk, intermux, internext, interpeer, interplug, interpub, interrank, interscribe, intersight, interskill, interspect, interstat, intersynth, intertest, intertrace, tldr-swinton, tool-time, tuivision.

## Compatibility

Historical symlinks at `/root/projects/<name>` previously pointed into this monorepo. These have been removed. The canonical path is `~/projects/Sylveste/`.
