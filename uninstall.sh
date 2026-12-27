#!/usr/bin/env bash
# uninstall.sh -- Remove our Claude Code and Codex plugins, and list what else may be left
#
# The same as "bash install.sh --uninstall". Options: --help, --dry-run, --keep-marketplace.

# Piped from curl we have no folder, and the current one may hold another install.sh.
if [[ ! -f "${BASH_SOURCE[0]:-}" ]]; then
    echo "Pipe install.sh instead, and end the command with: bash -s -- --uninstall" >&2
    exit 1
fi
exec bash "$(dirname "${BASH_SOURCE[0]}")/install.sh" --uninstall "$@"
