#!/usr/bin/env bash
# sync-roadmap-json.sh — generate docs/roadmap.json and docs/backlog.md.
#
# The generator is scripts/roadmap/, moved here unchanged from the interpath
# plugin (f968122c) before that plugin retires. It works in any project. This
# file adds what the monorepo needs: fixed name, fixed root. Keep it that way:
# two generators existed for four months once, and diverged.
#
# INTERFACE PRESERVED: $1 = roadmap json path, $2 = backlog markdown path,
# both defaulting under docs/. The com.arouth.sylveste-roadmap LaunchAgent
# calls this path with explicit arguments and needs no change.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_DOCS_DIR="$ROOT_DIR/docs"
OUTPUT="${1:-$ROOT_DOCS_DIR/roadmap.json}"
BACKLOG_OUTPUT="${2:-$ROOT_DOCS_DIR/backlog.md}"

GENERATOR="$ROOT_DIR/scripts/roadmap/sync-roadmap-json.sh"
if [[ ! -r "$GENERATOR" ]]; then
    echo "sync-roadmap-json: generator not found at $GENERATOR" >&2
    exit 1
fi

# Pinned, not inferred. The generator falls back to the lowercased basename of the
# project root, which yields "sylveste" here only because the directory happens
# to be named Sylveste. The script this replaces hardcoded the value, and a
# renamed checkout or a worktree under another name would otherwise silently
# change `project`, `kind`, and the backlog heading.
export ROADMAP_PROJECT="${ROADMAP_PROJECT:-sylveste}"
export ROADMAP_EXPECTED_PREFIX="sylveste"

# Run from the monorepo root: the generator resolves its project root with
# `git rev-parse --show-toplevel`, which reads the CURRENT DIRECTORY, not the
# script location. Invoked from inside a nested checkout it would scan that.
cd "$ROOT_DIR"

exec bash "$GENERATOR" "$OUTPUT" "$BACKLOG_OUTPUT"
