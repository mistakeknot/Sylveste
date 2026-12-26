# Sylveste — Reference

Companion to [sylveste-vision.md](./sylveste-vision.md). Module inventory, model routing stages, and adoption ladder.

---

## The Four Parts

What Sylveste is made of. See [architecture.md](./architecture.md) for details and [glossary.md](./glossary.md) for how the parts relate to the three code layers.

| Part | Components | State |
|------|------------|-------|
| **Where you work** | Aleph, Citadel, T3 Code | Works today |
| **Control and records** | Clavain, Beads, Alephcore (ships as `intercore`) | Works today |
| **Learning and model choice** | Elench (covers `interrank` and the successor to Interspect) | Compares models and review results today; the learning loop is planned |
| **Tools that run the agents** | Claude Code, Codex, Antigravity and other supported hosts | Works today |

## The Constellation

Modules in this repository, by architectural role.

### Infrastructure (L1)

| Module | What It Does |
|--------|-------------|
| **intercore** | Orchestration kernel, now called Alephcore — runs, phases, gates, dispatches, events, state, locks |
| **intermute** | Multi-agent coordination service (Go) — message routing between agents |

### Cross-cutting (no layer)

| Module | What It Does |
|--------|-------------|
| **interspect** | Earlier profiler, frozen since 24 December 2026; Elench is its successor |

### Operating System (L2)

| Module | What It Does |
|--------|-------------|
| **clavain** | Autonomous software agency — the opinionated workflow, skills, hooks, routing |
| **skaffen** | Small experimental agent for local models — standalone Go binary, OODARC agent loop, TUI via masaq |

### Core Drivers (Interverse plugins)

| Module | Capability |
|--------|-----------|
| **interflux** | Multi-agent review and research dispatch |
| **interlock** | Multi-agent file coordination |
| **interject** | Ambient research and discovery engine |
| **tldr-swinton** | Token-efficient code context |
| **intermux** | Agent visibility and session monitoring |
| **intersynth** | Multi-agent output synthesis |

Additional drivers cover artifact generation (interpath), document freshness (interwatch), plugin publishing (interpub), cross-AI review (interpeer), Notion sync (interkasten), TUI testing (tuivision), cognitive lenses (interlens), voice adaptation (interfluence), and more. The full listing is in [CLAUDE.md](../CLAUDE.md).

### Applications (L3)

| Module | What It Does |
|--------|-------------|
| **autarch** | Interactive TUI surfaces — Bigend, Gurgeh, Coldwine, Pollard |
| **intercom** | Multi-runtime AI assistant — Claude, Gemini, Codex with gate approvals and sprint notifications |

Every companion started as a tightly-coupled feature inside Clavain. Tight coupling is a feature during the research phase: build integrated, test under real use, extract when the pattern stabilizes enough to stand alone. The constellation represents crystallized research outputs. Each companion earned its independence through repeated, successful use.

## Model Routing

Model routing operates at three stages, each building on the one below:

**Stage 1: Kernel mechanism.** All dispatches flow through the kernel with an explicit model parameter. The kernel records which model was used, tracks token consumption, and emits events. *(Shipped.)*

**Stage 2: OS policy.** Plugins declare default model preferences. Clavain's routing table overrides per-project, per-run, or per-complexity-level. C1-C5 complexity classification drives model selection; not everything needs Opus. *(Shipped, static + complexity-aware routing.)*

**Stage 3: Adaptive optimization.** The agent fleet registry stores cost/quality profiles per agent×model combination. The composer optimizes the entire fleet dispatch within a budget constraint. "Run this review with $5 budget" → the composer allocates Opus to the 2 highest-impact agents and Haiku to the rest. Elench would update those profiles from outcome data, and propose changes as pull requests. *(Planned, where outcomes-per-dollar gets optimized.)*

## Adoption Ladder

Sylveste is adoptable incrementally — one step at a time. Each step adds capability on top of the previous:

**Step 1: Interverse (one driver).** Install a single companion plugin (`pollard` for code review, from the interflux repository, or `tldr-swinton` for code context). Works in vanilla Claude Code. No other Sylveste components are required.

**Step 2: Clavain (OS).** Install Clavain for the sprint workflow, quality gates, and brainstorm→ship lifecycle. Drivers are auto-discovered and integrated.

**Step 3: Alephcore (kernel).** Install `intercore` for durable state. Runs, phases, gates, and events persist across sessions. Crash recovery. Audit trails.

**Step 4: Autarch (apps).** Install Autarch for Citadel, which collects the questions that need your decision, and for the older terminal dashboards.

**Planned: Elench (learning).** Today `interrank` compares models, and nothing changes routing by itself. The planned loop learns from past runs and proposes better routes as pull requests.

Each step is optional. Step 1 is useful without Step 2. Step 2 is useful without Step 3. The stack rewards depth but doesn't demand it.

## Module Highlights

One-line descriptions of active companion plugins. See the [ecosystem snapshot](sylveste-roadmap.md) for the full module table with versions.

| Module | What It Does |
|--------|-------------|
| **intercheck** | Quality and session-health layer — prevents unsafe edits before damage occurs |
| **intercraft** | Architecture guidance and auditable agent-native design patterns |
| **interdev** | MCP and CLI developer workflows for discoverability and environment tooling |
| **interdoc** | AGENTS.md/CLAUDE.md governance sync and recursive documentation maintenance |
| **interfluence** | Voice and style adaptation by profile |
| **interform** | Visual and interaction quality for user-facing artifacts |
| **interject** | Ambient discovery and research execution |
| **interlearn** | Cross-repo solution document indexing and institutional knowledge reuse |
| **interlens** | Cognitive-lens platform for structured reasoning and belief synthesis |
| **interline** | Session state visibility with statusline signals |
| **intermap** | Project-level code mapping: registry, call graphs, impact analysis, architecture detection |
| **intermux** | Active agent session visibility and task progress |
| **internext** | Work proposal prioritization with value-risk scoring |
| **interpath** | Artifact generation: roadmaps, PRDs, visions, changelogs, status reports |
| **interphase** | Phase tracking, gate enforcement, and work discovery |
| **interpub** | Safe version bumping, publishing, and release workflows |
| **intersearch** | Semantic search and Exa-backed discovery |
| **interserve** | Codex-side classification and context compression |
| **interslack** | Workflow event → team communication bridge |
| **interstat** | Token consumption, workflow efficiency, and decision cost measurement |
| **interwatch** | Documentation freshness monitoring via 14 signal types with drift scoring |
| **tuivision** | TUI and terminal UI testing through scriptable sessions and screenshots |
