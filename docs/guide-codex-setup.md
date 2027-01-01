# Codex CLI Setup Guide

**Time:** 5 minutes

**Prerequisites:**
- A current [Codex CLI](https://openai.com/index/codex/). Older versions have no plugins: if `codex plugin --help` fails, update Codex first.
- Git

## Install

The main Sylveste installer (`install.sh`) does this for you when it finds `codex`. To do it yourself, use Codex's own plugin commands:

```bash
codex plugin marketplace add mistakeknot/interagency-marketplace
codex plugin add clavain@interagency-marketplace
```

Restart Codex afterwards.

If you have an older setup with links in `~/.agents/skills`, [remove it first](#change-from-the-older-setup). Otherwise Codex has every skill twice.

## Hooks

At the next start, Codex says that hooks need review. Hooks are programs in the plugin that run by themselves while you work, for example before an edit or at the end of a session. Codex runs none of them until you approve them. You can look at each one, trust them all, or continue without them.

The skills work without the hooks. Codex also warns that it runs some hooks differently from Claude Code, for example with a shorter time limit at the end of a session.

## Use

Ask for a skill by its name with a `$` in front of it:

```
$clavain:using-clavain
```

Codex also picks skills by itself when they fit your request. The `/clavain:…` commands in our other guides are for Claude Code.

## Verify

```bash
codex plugin list -m interagency-marketplace
```

`clavain@interagency-marketplace` must be in the list as installed and enabled. Name the marketplace, as above: in some versions, the command without it takes very long.

## Companion plugins

The installer adds only Clavain to Codex. You can add a companion, such as `interdoc`, yourself:

```bash
codex plugin add interdoc@interagency-marketplace
```

Most were made for Claude Code, so some do less in Codex.

## Update

Run `install.sh` again, or:

```bash
codex plugin marketplace upgrade interagency-marketplace
codex plugin add clavain@interagency-marketplace
```

The second command also turns Clavain on if you had turned it off. Restart Codex afterwards. It asks again about hooks that have changed.

## Uninstall

`bash install.sh --uninstall` removes our plugins from Claude Code and from Codex. For Codex alone:

```bash
codex plugin remove clavain@interagency-marketplace
codex plugin marketplace remove interagency-marketplace
```

Remove the plugins before the marketplace. Codex keeps a note of the hooks that you approved in `~/.codex/config.toml`, in the parts that start with `[hooks.state."clavain@interagency-marketplace`. You can delete those parts.

## Change from the older setup

Earlier versions downloaded our repositories to `~/.codex` or used a copy that you already had, linked their skills in `~/.agents/skills` and wrote prompts such as `/prompts:clavain-sprint`. That setup works as long as the copy is there, and `install.sh` leaves it alone. The plugin has the same skills, but not those prompts.

To change to the plugin:

1. See what is there. This only prints, and changes nothing:
   ```bash
   bash install.sh --uninstall --dry-run
   ```
2. Under "What may be left", check every link, prompt and folder in `~/.codex` and `~/.agents/skills`. The list can include your own links, for example when your fork has Clavain as an upstream remote. Skip any command that would remove something you want to keep. Avoid the older `install-codex.sh uninstall`. It deletes every prompt whose name starts with `clavain-`, including yours.
3. In `~/.codex/config.toml` and `~/.codex/AGENTS.md`, delete the parts between `BEGIN CLAVAIN` and `END CLAVAIN`. In `~/.codex/hooks.json`, delete the entries that name `clavain` (or `Clavain`), `codex-session-refresh.sh`, `remontoire-attention.sh` or `context-gateway.sh`. Otherwise, `codex-session-refresh.sh` keeps updating the older setup every day.
4. Install the plugin as described above and restart Codex.

Keep your own copy of the Clavain repository. If it lives directly under `~/.codex`, the preview may list the entire checkout for removal.

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `codex plugin` is unknown | Codex is too old | Update Codex |
| Skills don't appear after the install | Codex was not restarted | Quit Codex and start it again |
| `install.sh` says that there are no skills in `~/.agents/skills/clavain` or `~/.codex/skills/clavain` | The installer found no readable `SKILL.md` file there | Repair the old setup or [check the links before removing it](#change-from-the-older-setup), then run `install.sh` again |
| Every skill appears twice | The older setup is still there | [Change from the older setup](#change-from-the-older-setup) |
| `install.sh` says that Clavain is turned off | You turned it off in Codex | `codex plugin add clavain@interagency-marketplace` turns it on |
| "Hook failed" | A hook doesn't work in your setup | The skills still work. [Tell us](https://github.com/mistakeknot/Clavain/issues) which hook it is |
| The marketplace can't be added | No network, or GitHub can't be reached | Try `git ls-remote https://github.com/mistakeknot/interagency-marketplace.git` |
