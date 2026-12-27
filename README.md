# Sylveste

Sylveste orchestrates agents by human/machine comparative advantage.

It is an open-source agency platform for building software with agents: a kernel for evidence and events, operating layers for phase discipline and agent execution, and review loops that decide which work belongs to humans, which work belongs to machines, and which work needs both.

## Quick start

**Try one workflow offline.** [Stage a commit subject example](docs/interverse-package.md#stage-the-offline-starter)
from local Sylveste and Clavain sources with Python 3.9 or newer on macOS or
Linux. [Check the copy](docs/interverse-package.md#check-a-copy-or-an-upgrade)
before you inspect a skill, check a draft or use your own local generator. This
path needs no provider account, broker or agent configuration. To hand work
to another machine, [build a single Python file](docs/interverse-package.md#build-a-single-file-for-another-host)
that also verifies copies without a model.

### Full installation

Install Clavain and the companion ecosystem in one command:

```bash
curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
```

### Prerequisites

**Required:** [jq](https://jqlang.github.io/jq/), [Go 1.25+](https://go.dev/dl/), git

**Why Go?** The intercore kernel (`ic`) and `clavain-cli` are Go binaries built from source during installation. They need Go 1.25. Go 1.21 to 1.24 also works if its settings allow it to download that version, which they do by default.

**Recommended:** Python 3.10+ with PyYAML, [Node.js 20+](https://nodejs.org/), [yq v4](https://github.com/mikefarah/yq)

Install takes ~2 minutes (power user) or ~30 minutes (full platform). Disk: ~2 GB core, ~5 GB with the complete companion set.

### Managing your installation

```bash
bash install.sh --update      # Update to latest (skip first-time setup)
bash install.sh --uninstall   # Remove our Claude Code plugins, and list the rest with the commands to remove it
bash install.sh --dry-run     # Preview what would happen
```

Downloads and programs go to `~/.local/share/sylveste-installer`, with links to `ic` and `clavain-cli` in `~/.local/bin`. If you already have a program with one of those names, or an older version of ours, the installer leaves it alone and prints the command that makes room.

First-class agencies are discovered separately from plugins and installed only
when explicitly selected. For example, on a supported Linux host:

```bash
python3 scripts/interverse_agency.py --root . list
bash install.sh --agency=remontoire
python3 scripts/interverse_agency.py --root . doctor remontoire
```

The shared installer delegates to the agency's declared installer and uses its
safe defaults. Remontoire installs with its timer disabled; enabling or running
it remains an explicit operator action documented in
[the Remontoire README](https://github.com/mistakeknot/Remontoire#readme).

Then open Claude Code in your project and run:

```
/clavain:project-onboard
```

This sets up beads tracking, CLAUDE.md/AGENTS.md, docs structure, observability, and seeds your first roadmap. After that, use `/clavain:route` to start building.

## What you get

- **Comparative-advantage routing:** humans set intent and resolve judgment calls; agents execute bounded work and produce receipts.
- **Clavain:** the reference Claude Code rig for brainstorm → strategy → plan → execute → review → ship.
- **Interverse:** companion plugins that add review, phase tracking, doc freshness, semantic search, TUI testing, and other scoped capabilities.
- **Multi-model review:** Claude, Codex, and Oracle-style second opinions used where their different failure modes help.
- **Evidence loops:** Beads, Interstat and phase gates record what happened. Using that record to improve routing is [planned](docs/alephspect-vision.md).

## Guides

| Guide | Who it's for | Time |
|-------|-------------|------|
| [Power User Guide](docs/guide-power-user.md) | Claude Code users adding Clavain to their workflow | 10 min read |
| [Full Setup Guide](docs/guide-full-setup.md) | Users who want the complete platform (Go services, TUI tools) | 30 min setup |
| [Contributing Guide](docs/guide-contributing.md) | Developers who want to modify or extend Sylveste | 45 min setup |

## How it works

Most agent tools skip the product phases (brainstorm, strategy, specification) and jump straight to code generation. The thinking phases are where the real leverage is. Clavain makes them first-class:

1. **Discover**: scan backlog, surface ready work, recommend next task
2. **Brainstorm**: collaborative dialogue to explore the problem space
3. **Strategize**: structure ideas into a PRD with trackable features
4. **Plan**: write bite-sized implementation tasks with TDD
5. **Execute**: dispatch agents to implement bounded changes
6. **Review**: multi-agent quality gates catch issues before shipping
7. **Ship**: land the change with verification and session reflection

The result is not a claim that agents should replace developers. It is a workflow for deciding, with evidence, which parts of the loop machines can run and which parts still require human taste, context, or authority.

## Philosophy

Three principles, applied recursively: every action produces evidence, evidence earns authority, and authority is scoped and composed. The cycle compounds — more autonomy produces more data, more data improves routing, better routing cuts cost, lower cost enables more autonomy.

See [PHILOSOPHY.md](PHILOSOPHY.md) for the full design bets, tradeoffs, and convictions.

## Plugin ecosystem

The Interverse plugin layer is intentionally modular. Sylveste avoids listing every companion in this README because the useful public contract is the standard, not the inventory. See [docs/canon/plugin-standard.md](docs/canon/plugin-standard.md) for the plugin structure and [the interactive ecosystem diagram](https://generalsystemsventures.com/interchart/) (generated by [`scripts/interchart/regenerate-and-deploy.sh`](scripts/interchart/regenerate-and-deploy.sh)) for the current graph.

## Troubleshooting

| Problem | Symptom | Fix |
|---------|---------|-----|
| jq missing | `install.sh` exits immediately | `sudo apt install jq` or `brew install jq` |
| Go too old | Version check fails during install | Install Go 1.25+ from [go.dev](https://go.dev/dl/) |
| `ic` not found | Commands fail after install | Add `export PATH="$HOME/.local/bin:$PATH"` to your shell profile |
| ic build fails | Install exits with Go error | Check `go env GOPATH` and network access |
| Plugins missing | `/clavain:setup` shows gaps | Re-run `install.sh` with Claude Code running |
| `bd` hangs | Beads commands never return | Run `bash .beads/recover.sh` |

Run `/clavain:doctor` for a full health check.

## Architecture reference

Sylveste has four parts. This table is a map for contributors, not the public pitch. The [vision](docs/sylveste-vision.md) sets the direction, and [docs/architecture.md](docs/architecture.md) explains how the parts connect.

| Part | Component | What it does | Status |
|------|-----------|--------------|--------|
| Where you work | [Aleph](https://github.com/mistakeknot/aleph) | Agent workspace, forked from bb | Works today; moving to a thin plugin on stock bb |
| Where you work | [Citadel](https://github.com/mistakeknot/Autarch) | Questions that need your decision; lives in the Autarch repository | Works today |
| Where you work | [T3 Code](https://github.com/pingdotgg/t3code) | Agent workspace by another team | Works today |
| Control and records | [Clavain](https://github.com/mistakeknot/Clavain) | Workflow, rules and review | Works today |
| Control and records | [Beads](https://github.com/steveyegge/beads) | Tasks and who owns them; an outside project | Works today |
| Control and records | [Alephcore](https://github.com/mistakeknot/intercore) | Runs, checks and receipts; ships as `intercore` | Works today |
| Learning and model choice | Elench | Compares models ([`interrank`](https://github.com/mistakeknot/interrank)) and review results | Works today; does not change routing by itself |
| Learning and model choice | Elench | [Learns from past runs](docs/alephspect-vision.md) and suggests better routes; succeeds [Interspect](https://github.com/mistakeknot/interspect), whose automatic collection is frozen | Planned |
| Tools that run the agents | Claude Code, Codex, Antigravity and other supported hosts | Run the agents | Works today |

The [Interverse](https://github.com/mistakeknot/interagency-marketplace) plugins are the earlier toolset. They remain installable. The ones still needed are becoming separate components, and existing names keep working until callers move.

Also in the Sylveste family: [Remontoire](https://github.com/mistakeknot/Remontoire) (portfolio research and experiments), [Intermute](https://github.com/mistakeknot/intermute) (multi-agent coordination), [Intermesh](https://github.com/mistakeknot/intermesh) (Agent Skills registry and router), [interbase](https://github.com/mistakeknot/interbase) (SDK), interbench and [interband](https://github.com/mistakeknot/interband).

### Naming convention

All module names are **lowercase** except proper nouns such as **Aleph**, **Alephcore**, **Citadel**, **Clavain**, **Elench**, **Sylveste**, **Interverse**, **Autarch**, **Interspect**, and **Intercore**.

## License

MIT
