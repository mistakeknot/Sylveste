# Gemini CLI Setup Guide

**Time:** 5 minutes

**Prerequisites:**
- [Gemini CLI](https://github.com/google/gemini-cli) installed (`npm install -g @google/gemini-cli`)
- Git

## Quick Install

If you already ran the main Sylveste installer (`install.sh`) with `gemini` on your PATH, this is done. Its copy of the repository is in `~/.local/share/sylveste-installer/sylveste`: use that folder below, and update by running `install.sh` again.

## Fresh Install

Since Gemini CLI uses specialized `SKILL.md` instructions generated from the Interverse plugins, you should clone the `Sylveste` repository to your machine. It ships those files, and Gemini gets links to them.

1. **Clone the Sylveste Repository**
   Choose a stable location (e.g., `~/projects` or `~/.gemini/sylveste`):
   ```bash
   git clone https://github.com/mistakeknot/Sylveste.git ~/.local/share/Sylveste
   cd ~/.local/share/Sylveste
   ```

2. **Run the Gemini Installer**
   This script links the skills and slash commands that the repository ships. If something else of yours already has one of those names, it stays, and the script says so:
   ```bash
   bash scripts/install-gemini-interverse.sh install
   ```

This links each skill in `~/.local/share/Sylveste/.gemini/generated-skills` into your global `~/.gemini/skills` directory, and each command namespace in `~/.local/share/Sylveste/.gemini/commands` into `~/.gemini/commands`.

If you work on Sylveste itself, `scripts/gen-gemini-skills.sh` and `scripts/gen-gemini-commands.sh` regenerate those files. They overwrite what is there.

## Verify

Check that the skills are linked in the global scope:

```bash
gemini skills list --all
```

You should see `clavain`, `interdoc`, `tool-time`, `interflux`, and the rest of the Interverse companion skills in the list.

Check that the commands are linked:

```bash
find -L ~/.gemini/commands -maxdepth 2 -type f -name '*.toml' | rg 'clavain|interflux|interpath'
```

If Gemini is already running, use `/commands reload` to refresh command discovery without restarting the CLI.

## Update

When new features or upstream skills are added, pull the changes and re-run the installer to link what is new.

```bash
cd ~/.local/share/Sylveste
git pull
bash scripts/install-gemini-interverse.sh install
```

## Uninstall

If you ever wish to remove the Gemini skills globally:

```bash
cd ~/.local/share/Sylveste
bash scripts/install-gemini-interverse.sh uninstall
```

Then you may safely remove the `Sylveste` clone directory.

## Working with Clavain in Gemini CLI

Gemini CLI supports Sylveste slash commands through custom `.toml` command files. Namespaced paths under `.gemini/commands/` map directly to slash commands:

- `.gemini/commands/clavain/route.toml` → `/clavain:route`
- `.gemini/commands/interflux/flux-drive.toml` → `/interflux:flux-drive`
- `.gemini/commands/interpath/roadmap.toml` → `/interpath:roadmap`

To use the installed skills directly, you can also use the built-in `activate_skill` tool or let Gemini autonomously activate them depending on the task context.
