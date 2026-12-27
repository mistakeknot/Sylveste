#!/usr/bin/env bash
# uninstall.sh -- Remove our Claude Code plugins, and list what else may be left
#
# The same as "bash install.sh --uninstall". Options: --help, --dry-run, --keep-marketplace.
exec bash "$(dirname "${BASH_SOURCE[0]}")/install.sh" --uninstall "$@"
