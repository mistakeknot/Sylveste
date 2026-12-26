# Naming Conventions

How modules, top-level projects, and standalone components are named in Sylveste.

## The Rule

Names should be **two syllables**. Short enough to type, long enough to be distinct.

Examples: *Syl-veste*, *Clav-ain*, *Grid-fire*, *Au-tarch*.

## Two Naming Tiers

### Proper nouns (top-level projects, standalone infrastructure)

Drawn from science fiction — specifically the canon of authors whose work explores governance, autonomy, identity, memory, and posthuman systems:

| Author | Works we draw from |
|--------|-------------------|
| **Alastair Reynolds** | Revelation Space series — factions, governance, deep time |
| **Iain M. Banks** | Culture series — infrastructure, weapons, ship minds |
| **Gene Wolfe** | Book of the New Sun — memory, identity, unreliable narration |
| **Ada Palmer** | Terra Ignota — polycentric governance, jurisdiction, consent |
| **William Gibson** | Sprawl/Bridge/Jackpot trilogies — interfaces, mediation, stubs |
| **Alastair Reynolds** | (also) House of Suns, Poseidon's Children — deep time, settling |
| **China Mieville** | Bas-Lag, Embassytown — protocols, negotiation, alien cognition |

These names are **capitalized** as proper nouns. They get their own repos, their own identity. They name things that have architectural weight — top-level projects, layers, or paradigm-level infrastructure.

**Current proper nouns:**

| Name | Origin | What it names |
|------|--------|--------------|
| **Sylveste** | Reynolds — Dan Sylveste (Revelation Space protagonist) | The project / monorepo |
| **Clavain** | Reynolds — Nevil Clavain (protagonist) | L2 OS / workflow agency |
| **Autarch** | Wolfe — The Autarch (Book of the New Sun) | L3 TUI application |
| **Gridfire** | Banks — gridfire weapon (Consider Phlebas) | Cybernetic composition layer (brainstorm) |
| **Elench** | Banks — the Zetetic Elench (Excession) | Learning and model choice |
| **Interspect** | Original coinage (inter- + inspect/introspect) | Earlier profiler, frozen; Elench is its successor |
| **Alephcore** | Aleph + core | L1 orchestration kernel; the new name for Intercore |
| **Intercore** | Original coinage (inter- + core) | Alephcore's shipped package name |
| **Interverse** | Original coinage (inter- + universe) | The plugin ecosystem |
| **Zaka** | Banks — Cheradenine Zakalwe (Use of Weapons) | L2 universal CLI agent driver (tmux steering) |
| **Alwe** | Banks — Zakalwe (Use of Weapons) | L2 universal agent observation layer (CASS + MCP) |
| **Skaffen** | Banks — Skaffen-Amtiskaw (Use of Weapons) | Small experimental agent for local models |
| **Ockham** | Palmer — Ockham Saneer (Terra Ignota) | L2 factory governor |

### `inter-*` modules (plugins, companions, SDK)

The `inter-*` prefix describes components that occupy the space *between* things — bridges, boundaries, and connectors. These are **always lowercase**, even in prose. Each name should still aim for two syllables after the prefix (three total): *inter-flux*, *inter-lock*, *inter-path*.

The word after `inter-` should be a plain English noun or verb that hints at what the module does. No jargon, no abbreviations.

Good: `interlock` (coordination), `interflux` (review flows), `interpath` (doc routing)
Bad: `interdbsync`, `interllmgw`, `interCfg`

## How to Pick a Name

**For a new top-level project or standalone component:**

1. Two syllables, from the SF canon above
2. The name should *feel* right for the thing — evocative, not a literal mapping
3. Check for CLI conflicts: `which <name>`, `apt list <name>`, `brew search <name>`
4. Must work lowercase as a command: `gridfire run`, `sylveste status`
5. Must not collide with existing names in the ecosystem

**For a new `inter-*` plugin:**

1. `inter` + one-syllable English word (two syllables total after prefix)
2. The word should hint at function without being too literal
3. Check the existing list for conflicts (see Checking for Collisions below)
4. Must work as: `interverse/<name>/`, `github.com/mistakeknot/<name>`

## Checking for Collisions

Before choosing a name, check what's already taken:

```bash
# List all inter-* modules
ls -d interverse/inter* core/inter* sdk/inter* 2>/dev/null | xargs -I{} basename {}

# List all proper-noun modules (non inter-* dirs with their own .git)
find apps os core -maxdepth 2 -name .git -printf '%h\n' 2>/dev/null | xargs -I{} basename {} | grep -v '^inter'
```

## What Not to Do

- Don't pick a name and then justify it — if you have to explain why "Zakalwe" means "build system," the name doesn't work
- Don't theme-lock authors to architectural roles — Banks isn't "only for infrastructure"
- Don't use three-syllable proper nouns — *Severian*, *Embassytown*, *Matrioshka* are too long
- Don't abbreviate — `ctlsh` and `rcptOS` look like typos
- Don't use names that are also common English words — `gate`, `flow`, `receipt` are concepts, not module names
