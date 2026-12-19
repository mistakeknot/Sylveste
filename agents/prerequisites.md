# Prerequisites & Conventions

## Required Tools

All pre-installed on this server:

| Tool | Used by | Purpose |
|------|---------|---------|
| `jq` | interbump, hooks | JSON manipulation |
| `uv` | tldr-swinton, intersearch | Python package management |
| `go` (1.24+ for intermute/Skaffen/interband, 1.22+ for intercore/masaq) | intermute, intercore, interlock, interbench, Skaffen, masaq, interband | Go builds and tests |
| `node`/`npm` | scripts/interchart | Ecosystem diagram scanner/generator |
| `python3` | tldr-swinton, tool-time | CLI tools, analysis scripts |
| `bd` | all | Beads issue tracker CLI |

## Secrets

In environment or dotfiles — never commit:

- `EXA_API_KEY` — Exa search API for interflux research agents

## Go Module Path Convention

All first-party Go modules declare canonical module paths matching `github.com/mistakeknot/<module-name>`, where `<module-name>` matches the directory basename (e.g., `core/intercore` declares `github.com/mistakeknot/intercore`).

- **Replace directives** use relative filesystem paths from the module's own directory (e.g., `../../core/intermute`), never symlinks.
- **CI guard**: `scripts/check-go-module-paths.sh` validates all in-scope `go.mod` files. Excludes `research/`, `.external/`, and `testdata/` directories.
- Third-party or vendored modules (under `.external/`, `research/`) are exempt from this convention.
