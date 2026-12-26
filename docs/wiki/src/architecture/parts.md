# Parts and layers

Sylveste has 4 parts:

| Part | Components |
|------|------------|
| Where you work | Aleph, Citadel, T3 Code |
| Control and records | Clavain, Beads, Alephcore |
| Learning and model choice | Elench |
| Tools that run the agents | Claude Code, Codex, Antigravity and other supported hosts |

`docs/architecture.md` says what works in each part and what is planned.

"Part" says what Sylveste is made of. "Layer" (L1, L2, L3) is the dependency
level of the code in this repository:

| Project | Layer | Role |
|---------|-------|------|
| Intercore | L1 | Orchestration kernel (Go CLI `ic`), now called Alephcore |
| Clavain | L2 | Autonomous software agency (OS layer) |
| Interverse | L2 | Companion plugins (drivers) that extend Clavain |
| Skaffen | L2 | Small experimental agent for local models |
| Autarch | L3 | Citadel and older terminal dashboards |
| Interspect | cross-cutting | Earlier profiler, frozen since 24 December 2026; Elench is its successor |
