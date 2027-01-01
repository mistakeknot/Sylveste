# Sylveste

Sylveste is a toolkit for people running several coding agents in [T3 Code](https://github.com/pingdotgg/t3code) or [bb](https://getbb.app/). In T3 Code, one request lists the decisions waiting for you across your project’s threads.

**Our goal — Start work anywhere. Pick it up anywhere. Know what happened.**

You should be able to switch apps or machines and still see who did what and which checks ran.

## What’s waiting on me?

In our T3 Code test project, one thread finished a tag filter. Another needed a library to export PDFs. A third asked how to store timestamps.

[Clavain](https://github.com/mistakeknot/Clavain) is Sylveste’s plugin for coding agents. We tried its `open-asks` skill in a new Codex thread.

```text
Use $clavain:open-asks to show what is waiting on me in meadow-cli.
```

> ## Needs you
>
> 1. **Choose the timestamp format for notes.** Work is paused until you decide.
>    - **Plain-text lines (recommended)** — `2027-01-01 | text`. Preserves existing search and tag filtering.
>    - **JSONL** — supports structured metadata but requires changes to existing readers.
>
> …

The reply linked to the **Storage format** thread and listed what it checked and skipped. Replace `meadow-cli` with your T3 Code project name.

## Install

**For this setup** you need Bash, curl, Git, [jq](https://jqlang.org/), [Go 1.25+](https://go.dev/dl/) and a signed-in Codex CLI with `codex plugin` support. Put `~/.local/bin` on your `PATH`.

**Optional tools** include `bd` for [Beads](https://github.com/gastownhall/beads) tasks, Python 3.10+ with PyYAML, [Node.js 20+](https://nodejs.org/) and [yq v4](https://github.com/mikefarah/yq).

**Preview the [installer](install.sh) first.**

```bash
curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash -s -- --dry-run
```

- The installer saves downloads in `~/.local/share/sylveste-installer`, builds `ic` to track runs, links it in `~/.local/bin` and initializes `~/.clavain/intercore.db`. Our test home directory used about 1.8 GB afterward.
- It installs Clavain wherever it finds Codex or Claude Code, including standalone installations. If it finds Gemini CLI, it links skills and slash commands.
- If it finds Claude Code, it installs companion plugins and **turns off up to eight official plugins that conflict with Clavain**. It names them afterward. The preview warns about this, and lists the plugins if Claude Code already has Clavain cached.

Check for `code-review`, `pr-review-toolkit`, `code-simplifier`, `commit-commands`, `feature-dev`, `claude-md-management`, `frontend-design` and `hookify` before installing.

```bash
curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
```

Open a **new Codex thread** in T3 Code or bb. Neither app needs a restart. Restart standalone Codex and review any [hooks](docs/guide-codex-setup.md#hooks) before trusting them.

### Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash -s -- --uninstall
```

After you confirm in the terminal, this removes `interagency-marketplace` and all its Claude Code and Codex plugins. It leaves official plugins, Gemini links, `ic`, downloads and the database in place and **doesn’t turn disabled plugins back on**.

Re-enable plugins with `claude plugin enable <name>`. Review the printed cleanup commands and use their paths with the [Codex](docs/guide-codex-setup.md#uninstall) and [Gemini](docs/guide-gemini-setup.md#uninstall) guides.

## What works today

We tested Codex threads in T3 Code 0.1.18 and bb 0.52.0 with Clavain 0.6.357. We didn’t test Claude Code threads.

- **T3 Code** — `open-asks` skips settled threads. Don’t rely on it for a list of finished or stuck work.
- **bb** — New Codex threads load Clavain’s skills. `$clavain:aleph-verify` ran tests and reported the command, exit code and test counts. The decision list doesn’t work in bb yet.

## Who can skip it?

You can skip this if you work in one thread or need to resume a T3 Code job in bb. That handoff is still a goal.

## Links

[Codex setup](docs/guide-codex-setup.md) · [Claude Code setup](docs/guide-power-user.md) · [Full setup](docs/guide-full-setup.md) · [Vision](docs/sylveste-vision.md) · [Architecture](docs/architecture.md) · [Contributing](docs/guide-contributing.md) · [MIT license](LICENSE)
