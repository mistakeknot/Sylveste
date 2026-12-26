# Sylveste — Agent Development Guide

Open-source autonomous software development agency platform. Four parts: where you work (Aleph, Citadel, T3 Code), control and records (Clavain, Beads, Alephcore), learning and model choice (Elench), and the tools that run the agents (Claude Code, Codex, Antigravity). The code in this repository has three layers (L1 kernel, L2 OS, L3 apps). 66 Interverse plugin manifests, 19 with MCP servers.

## Quick Reference

```bash
bd ready                                  # See available work
git rev-parse --show-toplevel             # Verify which repo you're in
cd interverse/<name> && uv run pytest tests/structural/ -v  # Plugin tests
cd core/intercore && go test ./...        # Kernel tests
ic publish --patch                        # Publish plugin (Go CLI)
scripts/bump-version.sh <ver>             # Publish plugin (shell)
bd backup && bash .beads/push.sh && git push  # Complete work after commit
```

## Topic Guides

| Topic | File | Covers |
|-------|------|--------|
| Architecture | [agents/architecture.md](agents/architecture.md) | Overview, glossary, directory layout, dependency chains, compatibility |
| Session Protocol | [agents/session-protocol.md](agents/session-protocol.md) | Agent quickstart, git autosync, instruction loading order, landing the plane, memory provenance |
| Design Doctrine | [agents/design-doctrine.md](agents/design-doctrine.md) | Philosophy filters, anti-patterns, brainstorming/planning guidelines |
| Development Workflow | [agents/development-workflow.md](agents/development-workflow.md) | Running/testing by module type, publishing, cross-repo changes |
| Plugin Publishing | [agents/plugin-publishing.md](agents/plugin-publishing.md) | Publish gate, version bumping (interbump), ecosystem diagram |
| Beads Workflow | [agents/beads-workflow.md](agents/beads-workflow.md) | Bead tracking, label taxonomy, recovery scripts, roadmap |
| Critical Patterns | [agents/critical-patterns.md](agents/critical-patterns.md) | Six must-know patterns from production failures |
| Prerequisites | [agents/prerequisites.md](agents/prerequisites.md) | Required tools, secrets, Go module path convention |
| Operational Guides | [agents/operational-guides.md](agents/operational-guides.md) | Guide index, prior solutions search, prior art pipeline, operational notes |
| Worktree-first Coordination | [docs/guide-worktree-first-coordination.md](docs/guide-worktree-first-coordination.md) | When worktrees are required, native isolation vs interlock coordination, beads-from-worktrees, nested-repo rule, doctor checks |
| v1.0 Roadmap | [docs/roadmap-v1.md](docs/roadmap-v1.md) | Parallel track model (Autonomy, Safety, Adoption), version gates, milestone exit criteria |

## Conventions

**Naming:** All module names are lowercase (`interflux`, `intermute`). Exceptions (proper nouns): Aleph, Alephcore, Citadel, Elench, Clavain, Interverse, Sylveste, Autarch, Interspect, Intercore, Skaffen, Zaka, Alwe, Ockham, Sonnerie. GitHub repos: `github.com/mistakeknot/<name>`. Alephcore still ships as `intercore`; keep shipped package, command and directory names until a rename ships. Top-level project directories use proper casing (`os/Clavain/`, `apps/Autarch/`). Never create lowercase duplicates — causes triple-loading. See also [CONVENTIONS.md](CONVENTIONS.md) for artifact paths.

**Plugin collisions:** Claude Code autodiscovers all `.claude-plugin/plugin.json` in the monorepo. One canonical owner per command/skill — when extracted from Clavain, remove from Clavain's plugin.json. Extracted plugins own their domain. Delegation facades (namespaced commands like `interwatch:watch`) are safe.

**Work tracking:** Beads (`bd create/close`) is the canonical tracker for Sylveste-internal work. All Sylveste agents and contributors track work in beads inside this repo — do not duplicate it via TODO files or markdown checklists. External rigs (superpowers, GSD, compound-engineering) ship their own task surfaces; that tracking belongs to those rigs and is not displaced by this rule. See [agents/beads-workflow.md](agents/beads-workflow.md).

**Git workflow:** `main` is protected (required checks, PR only). Owners and agents land through a branch plus PR, never a direct push; autosync pushes to `main` fail silently. External contributors: fork + PR. See [docs/guide-contributing.md](docs/guide-contributing.md).

**Worktrees:** Native Claude Code worktrees isolate file edits; interlock coordinates agents that share a tree. Mutating agent/workflow fan-outs default to `isolation: worktree`, **per nested repo** — a root-repo worktree materializes almost none of the nested plugins, so root operations that touch nested repos (publish waves, cross-repo sweeps) run against the main checkout. See [docs/guide-worktree-first-coordination.md](docs/guide-worktree-first-coordination.md).

**Token discipline:** The estate's workload is output-dominated (2026-02-28 baseline: output tokens ≈ 97% of cost), and Claude Fable 5.1 leans toward whole-file rewrites and one tool call per turn. So: surgically edit a file rather than rewrite it when the result is the same; in agent loops, first list what you need next, then request every item that doesn't depend on another's result in one response; keep changes and committed tests to what the task asks for, and report anything else as a follow-up. Source: Anthropic's Fable 5.1 prompting guide; rationale and experiments in `2026-09-14-frontier-harness-delta.md` (internal doc, not in the public tree).

**Philosophy alignment:** When planning, brainstorming, or reviewing changes in any module, read that module's `PHILOSOPHY.md`. Add two short lines to planning outputs: **Alignment** (how it supports the module's purpose) and **Conflict/Risk** (any tension, or 'none'). If a high-value change conflicts, either adjust the plan or create follow-up to update the module's `PHILOSOPHY.md`.

## Recent Changes

**Kimi Code host support.** Kimi Code CLI is now a fourth supported host alongside Claude Code, Codex, and Gemini. `scripts/gen-kimi-manifests.py` translates every `.claude-plugin/plugin.json` into a native `kimi.plugin.json` (skills/commands paths, MCP `${CLAUDE_PLUGIN_ROOT}` resolution, hook flattening with tool-matcher mapping); `scripts/kimi-hook-bridge.sh` lets Claude-format hook scripts run under Kimi's hook protocol; `os/Clavain/scripts/install-kimi.sh` (mirroring `install-codex.sh`) handles skills symlinks into `~/.agents/skills/`, MCP merge into `~/.kimi-code/mcp.json`, managed hooks block in `config.toml`, doctor, and uninstall. Top-level `install.sh`/`uninstall.sh` gained `command -v kimi`-gated blocks. User guide: [docs/guide-kimi-host.md](docs/guide-kimi-host.md). Known gap: Claude-format custom subagent definitions (`agents/*.md`) have no Kimi equivalent.

**interlab v0.4.2 — Mutation store and provenance tracking.** The `internal/mutation/` package adds a SQLite-backed mutation history store at `~/.local/share/interlab/mutations.db` with three new MCP tools:
- `mutation_record` — Persist an approach attempt with hypothesis, quality signal, and provenance (inspired_by, session_id, campaign_id). Returns `is_new_best` status.
- `mutation_query` — Query mutation history by task_type, campaign, quality threshold. Returns mutations sorted by quality (best first). Use at campaign start to seed hypotheses.
- `mutation_genealogy` — Trace inspired_by provenance chains to visualize idea evolution across sessions and campaigns.

**Agent quality benchmark.** `interverse/interlab/scripts/agent-quality-benchmark.sh` scores agent `.md` files and emits `METRIC agent_quality_score=N.NNNN` lines for use as interlab campaign benchmark commands.

**Plugin quality scanner.** `interverse/interlab/scripts/scan-plugin-quality.sh` scores all Interverse plugins via `plugin-benchmark.sh`, ranks by PQS, and outputs a report. `scripts/generate-campaign-spec.sh` converts scan results into campaign specs consumable by `plan_campaigns` for automated multi-plugin improvement.

**Delta sharing via interlock.** After recording a mutation, `/autoresearch` broadcasts it via interlock's `broadcast_message` (topic: `"mutation"`) so parallel sessions discover and build on each other's approaches. At campaign start, agents check `list_topic_messages` for cross-session mutations alongside `mutation_query`. Broadcasting is best-effort — failure does not block the campaign.

## Session Close Protocol

One protocol: the generated "Session Completion" list below. Two steps it does not carry: stage only intentional files (`git add <files>`, never `git add .`), and run `bd orphans` before the final `bd backup` so beads finished during the session close with it. Work is not complete until `git push` succeeds. Long form: [agents/session-protocol.md](agents/session-protocol.md).

<!-- bv-agent-instructions-v1: beads commands and workflow covered in agents/beads-workflow.md -->

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:ca08a54f -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for Sylveste-internal task tracking — do not duplicate it via TodoWrite, TaskCreate, or markdown TODO lists. External rigs with their own task surfaces (superpowers, GSD, compound-engineering) are unaffected.
- Run `bd prime` for detailed command reference and session close protocol

## Session Completion

When ending a work session, work through the steps below before handing off — the change isn't landed until `git push` succeeds.

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Push to remote**:
   ```bash
   bd backup
   bash .beads/push.sh
   git push
   git status  # MUST show "up to date with origin"
   ```
5. **Clean up** - Clear stashes, prune remote branches
6. **Verify** - All changes committed AND pushed
7. **Hand off** - Provide context for next session
<!-- END BEADS INTEGRATION -->
