# Full Setup Guide

**Time:** 30 minutes

**Prerequisites:**
- [Claude Code](https://claude.ai/download) installed
- Go 1.24+ (`go version`) — the installer needs 1.25 for the kernel, and Go 1.24 downloads it by itself unless you turned that off
- Node.js 20+ (`node --version`)
- Python 3.10+ (`python3 --version`)
- jq (`jq --version`)
- tmux (optional, for Autarch Coldwine)

## Step 1: Install Clavain + Interverse

```bash
curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
```

Then open Claude Code and install companion plugins:

```
/clavain:setup
```

## Step 2: Install Beads CLI

Beads is the git-native issue tracker that powers Clavain's work discovery and sprint tracking.

```bash
go install github.com/mistakeknot/beads/cmd/bd@latest
```

Verify:
```bash
bd version
```

You don't need to run `bd init` manually — `/clavain:project-onboard` handles it (see Step 8).

## Step 3: Build Intercore (orchestration kernel)

Intercore (`ic`) provides the orchestration kernel: runs, dispatches, gates, and agent lifecycle management.

```bash
git clone https://github.com/mistakeknot/Sylveste.git
cd Sylveste
# From the repo root:
cd core/intercore
go build -o ic ./cmd/ic
```

Move to your PATH:
```bash
cp ic ~/.local/bin/
```

Verify:
```bash
ic version
```

## Step 4: Codex CLI (optional)

If you also use the Codex CLI, the main installer (`install.sh`) adds the Clavain plugin to it when it finds `codex`. Verify:

```bash
codex plugin list -m interagency-marketplace
```

`clavain@interagency-marketplace` must be in the list as installed and enabled.

If you installed Codex after running the main installer, run the installer again or add the plugin yourself:

```bash
codex plugin marketplace add mistakeknot/interagency-marketplace
codex plugin add clavain@interagency-marketplace
```

Restart Codex afterwards. It asks whether you trust the plugin's hooks. See the [Codex Setup Guide](guide-codex-setup.md) for these, for changing from the older setup, and for troubleshooting.

## Step 5: Build Intermute (optional)

Intermute is the multi-agent coordination service. Only needed if you run multiple Claude Code sessions editing the same repository simultaneously.

```bash
# From the repo root:
cd core/intermute
go build -o intermute ./cmd/intermute
cp intermute ~/.local/bin/
```

Start the service:
```bash
intermute serve
```

## Step 6: Build Autarch (optional)

Autarch provides TUI interfaces for agent monitoring and project management:
- **Bigend**: dashboard with agent status, sprint progress, system health
- **Gurgeh**: spec viewer with research overlay
- **Coldwine**: project planning with epics, stories, and tasks
- **Pollard**: competitive intelligence and market research

```bash
# From the repo root:
cd apps/autarch
go build ./cmd/...
```

Requires tmux for Coldwine's multi-pane layout.

## Step 7: Oracle setup (optional)

Oracle enables cross-AI review by sending prompts to GPT-5.2 Pro via a headless browser. This powers the `/interpeer` escalation workflow.

Setup requires:
- Chrome/Chromium
- Xvfb (for headless operation)
- A ChatGPT account

See the [Oracle CLI reference](https://github.com/mistakeknot/oracle-cli) for detailed setup instructions.

## Verification

Run the full health check:

```
/clavain:doctor
```

Expected: all checks green. The output includes plugin version, MCP connections, beads CLI, companion plugin count, and hook status.

## Step 8: Set up your project

With everything installed, set up your project with full automation:

```
/clavain:project-onboard
```

This initializes beads tracking, generates CLAUDE.md/AGENTS.md, creates the docs/ structure, configures observability (drift detection), and seeds a vision doc, PRD, and roadmap from your goals. Safe to re-run on partially set up projects.

## What's next

Start working: `/clavain:route`

Read the workflow guide: [Power User Guide](guide-power-user.md)

Want to contribute? See [Contributing Guide](guide-contributing.md)
