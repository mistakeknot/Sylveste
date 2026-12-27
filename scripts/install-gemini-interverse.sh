#!/usr/bin/env bash
# Install Clavain + Interverse skills for Gemini CLI.
# Links the generated skills and slash commands of this checkout into Gemini's global folders.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PROJECT_COMMANDS_DIR="$PROJECT_ROOT/.gemini/commands"
GEMINI_HOME="${GEMINI_HOME:-${GEMINI_CLI_HOME:-$HOME}/.gemini}"
GEMINI_SKILLS_DIR="${GEMINI_SKILLS_DIR:-$GEMINI_HOME/skills}"
GEMINI_COMMANDS_DIR="${GEMINI_COMMANDS_DIR:-$GEMINI_HOME/commands}"

ACTION="install"
if [[ $# -gt 0 && "${1#-}" == "$1" ]]; then
  ACTION="$1"
  shift
fi

# Only a link into this checkout is ours.
is_our_link() {
    [[ -L "$1" && "$(readlink "$1")" == "$PROJECT_ROOT"/.gemini/* ]]
}

# Make link $2 to $1. Whatever else has that name stays, and is named.
safe_link() {
    mkdir -p "$(dirname "$2")"
    if is_our_link "$2"; then
        rm -f "$2"
    elif [[ -e "$2" || -L "$2" ]]; then
        echo "Kept $2, so ours was not linked. To use ours, move that one away and run this again"
        return 0
    fi
    ln -s "$1" "$2"
}

if [[ "$ACTION" == install ]] && ! command -v gemini &>/dev/null; then
    echo "Error: Gemini CLI (gemini) not found on PATH."
    echo "Install with: npm install -g @google/gemini-cli"
    exit 1
fi

case "$ACTION" in
    install)
        echo "Linking skills to Gemini global scope..."
        # Not with "gemini skills link", which deletes a skill of yours that has the same name.
        for skill_dir in "$PROJECT_ROOT/.gemini/generated-skills"/*; do
            [[ -d "$skill_dir" ]] || continue
            safe_link "$skill_dir" "$GEMINI_SKILLS_DIR/$(basename "$skill_dir")"
            if [[ -e "$HOME/.agents/skills/$(basename "$skill_dir")" ]]; then
                echo "Note: Gemini uses the skill of that name in ~/.agents/skills instead of $skill_dir"
            fi
        done

        echo "Linking Gemini slash commands to global scope..."
        mkdir -p "$GEMINI_COMMANDS_DIR"
        for namespace_dir in "$PROJECT_COMMANDS_DIR"/*; do
            [[ -d "$namespace_dir" ]] || continue
            namespace="$(basename "$namespace_dir")"
            safe_link "$namespace_dir" "$GEMINI_COMMANDS_DIR/$namespace"
        done

        echo "Gemini custom commands are available from:"
        echo "  project: $PROJECT_COMMANDS_DIR"
        echo "  global:  $GEMINI_COMMANDS_DIR"

        echo "Successfully installed Gemini CLI skills and slash commands."
        ;;
    uninstall)
        echo "Removing links to Gemini skills and slash commands..."
        for link_path in "$GEMINI_SKILLS_DIR"/* "$GEMINI_COMMANDS_DIR"/*; do
            if is_our_link "$link_path"; then
                rm -f "$link_path"
            fi
        done

        echo "Successfully uninstalled Gemini CLI skills and slash commands."
        ;;
    *)
        echo "Usage: $0 [install|uninstall]"
        exit 1
        ;;
esac
