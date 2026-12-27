#!/usr/bin/env bash
# install.sh -- Curl-fetchable installer for Sylveste (Clavain + Interverse)
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
#   bash install.sh [--help] [--dry-run] [--verbose] [--update] [--uninstall] [--agency=<name>]
#
# Flags:
#   --help        Show this usage message and exit
#   --dry-run     Show what would happen without executing
#   --verbose     Enable debug output
#   --update      Update existing installation (skip first-time setup)
#   --uninstall   Remove Sylveste components (Clavain, companions, ic, Codex/Gemini skills)
#   --agency=NAME Explicitly install one first-class agency and exit

set -euo pipefail

# The braces make bash read the whole script before it runs anything. Piped from
# curl, a cut-off download then does nothing, and no command can read the rest
# of the script as its own input.
{

# Local sources are used only from the folder this script is in, whatever the
# current directory is: that may be somebody else's project. Empty when piped in.
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
DRY_RUN=false

# Set inside a Git hook, for example. They would make every git below use that repository.
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE

# This script must work alone, so it carries its own copy of the helpers in
# lib/installer-common.sh (used by uninstall.sh). A test keeps the two the same.
# --- Colors (TTY-aware) ---
if [ -t 1 ]; then
    RED='\033[0;31m'
    GREEN='\033[0;32m'
    YELLOW='\033[0;33m'
    BLUE='\033[0;34m'
    BOLD='\033[1m'
    DIM='\033[2m'
    RESET='\033[0m'
else
    RED=''
    GREEN=''
    YELLOW=''
    BLUE=''
    BOLD=''
    DIM=''
    RESET=''
fi

# --- Logging ---
log() { printf "%b\n" "$*"; }
success() { printf "${GREEN}  ✓ %s${RESET}\n" "$*"; }
warn() { printf "${YELLOW}  ! %s${RESET}\n" "$*"; }
fail() { printf "${RED}  ✗ %s${RESET}\n" "$*"; }

# --- Command execution (dry-run aware) ---
# Requires DRY_RUN to be set by the sourcing script.
run() {
    if [[ "$DRY_RUN" == true ]]; then
        printf "${DIM}  [DRY RUN] %s${RESET}\n" "$*"
        return 0
    fi
    "$@"
}
# --- End of shared helpers ---

# Run a command quietly. If it fails, show the last lines it printed.
try() {
    local out
    if out=$("$@" 2>&1); then
        return 0
    fi
    printf '%s\n' "$out" | tail -n 8 | sed 's/^/      /'
    return 1
}

in_dir() { (cd "$1" && shift && "$@"); }

# --- What is ours ---
# A name or a place proves nothing. Before this script runs, updates, overwrites, moves
# or removes something that was already there, one of these must show that it is ours.

# The GitHub repository of ours that folder $1 is a checkout of, in lower case. Empty
# when it is somebody else's, and a failure when we can't tell.
our_repository() {
    local origin
    # With --git-dir, git doesn't go on looking in the folders above.
    origin=$(git --git-dir="$1/.git" config --local --get remote.origin.url 2>/dev/null) || return 1
    origin=$(printf '%s' "$origin" | tr '[:upper:]' '[:lower:]')
    origin="${origin%.git}"
    case "$origin" in
        https://github.com/mistakeknot/*|git@github.com:mistakeknot/*|ssh://git@github.com/mistakeknot/*)
            printf '%s' "${origin##*mistakeknot/}" ;;
    esac
}
our_checkout() { [[ "$(our_repository "$1")" == "$2" ]]; }

# Did Go build program $1 from our repository $2? Go writes that path into the file.
our_program() {
    [[ -f "$1" ]] && LC_ALL=C grep -Eq "github\.com/mistakeknot/([a-z]+/)*$2/cmd/$(basename "$1")" "$1" 2>/dev/null
}
# --- End of what is ours ---

# Clone our repository $1, or update the copy that is already in $2.
# Fails when there is no checkout of ours in that place afterwards.
fetch_checkout() {
    local url="https://github.com/mistakeknot/$1.git" dir="$2" repo
    repo=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')
    if [[ -n "$(ls -A "$dir" 2>/dev/null)" ]] && ! our_checkout "$dir" "$repo"; then
        warn "$dir isn't a checkout of $url, so nothing in it is used or changed. Move it away and run this again"
        return 1
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would clone or update ${url} in ${dir}${RESET}"
        return 0
    elif [[ -d "$dir/.git" ]]; then
        log "  Updating $dir"
        try git -C "$dir" pull --ff-only || warn "Update failed, using the copy that is already there"
        try git -C "$dir" submodule update --init --recursive || warn "Could not update every part of $dir"
    else
        log "  Cloning $url"
        try git clone --recursive "$url" "$dir" || warn "Could not clone $url completely"
    fi
    our_checkout "$dir" "$repo"
}

# --- State ---
VERBOSE=false
UPDATE_ONLY=false
UNINSTALL=false
AGENCY=""
CACHE_DIR="${HOME}/.claude/plugins/cache"

# What this run really did. Each part ends as installed, present, failed or skipped.
IC_BIN="${HOME}/.local/bin/ic"
KERNEL=failed   KERNEL_WHY=""
PLUGIN=failed   PLUGIN_WHY=""  PLUGIN_OFF=false
COMPANIONS=skipped  COMPANIONS_WHY=""
DISABLED=""
CODEX=skipped   CODEX_WHY=""
GEMINI=skipped  GEMINI_WHY=""
KIMI=skipped    KIMI_WHY=""

# --- Parse arguments ---
for arg in "$@"; do
    case "$arg" in
        --help|-h)
            cat <<'USAGE'
install.sh -- Curl-fetchable installer for Sylveste (Clavain + Interverse)

Usage:
  curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
  bash install.sh [--help] [--dry-run] [--verbose] [--update] [--uninstall] [--agency=<name>]

Flags:
  --help        Show this usage message and exit
  --dry-run     Show what would happen without executing
  --verbose     Enable debug output
  --update      Update existing installation (skip first-time setup)
  --uninstall   Remove Sylveste components (prompts for confirmation)
  --agency=NAME Explicitly install one discovered first-class agency and exit

Prerequisites:
  Required: jq, git, Go 1.25+ (builds ic kernel and clavain-cli; Go 1.21-1.24
            also works when it may download the newer version itself)
  Optional: Claude Code CLI, Codex CLI, Gemini CLI, Beads CLI (bd)

Go is required because the intercore kernel (ic) and clavain-cli are Go
binaries built from source during installation. Install Go from https://go.dev/dl/
USAGE
            exit 0
            ;;
        --dry-run) DRY_RUN=true ;;
        --verbose) VERBOSE=true ;;
        --update) UPDATE_ONLY=true ;;
        --uninstall) UNINSTALL=true ;;
        --agency=*)
            AGENCY=${arg#*=}
            if [[ -z "$AGENCY" ]]; then
                printf '%s%s%s\n' "$RED" '--agency requires a name' "$RESET"
                exit 1
            fi
            ;;
        *)
            printf "${RED}Unknown flag: %s${RESET}\n" "$arg"
            printf "Run with --help for usage.\n"
            exit 1
            ;;
    esac
done

if [[ -n "$AGENCY" ]]; then
    if [[ "$UNINSTALL" == true ]]; then
        printf '%s%s%s\n' "$RED" '--agency cannot be combined with --uninstall' "$RESET"
        exit 1
    fi
    if [[ -z "$SCRIPT_DIR" ]]; then
        fail "--agency needs a Sylveste checkout: clone the repository and run install.sh from there"
        exit 1
    fi
    AGENCY_ROOT="${SYLVESTE_ROOT:-$SCRIPT_DIR}"
    AGENCY_ARGS=(--root "$AGENCY_ROOT" install "$AGENCY")
    [[ "$DRY_RUN" == true ]] && AGENCY_ARGS+=(--dry-run)
    exec python3 "$SCRIPT_DIR/scripts/interverse_agency.py" "${AGENCY_ARGS[@]}"
fi

debug() {
    if [[ "$VERBOSE" == true ]]; then
        printf "${DIM}  [debug] %s${RESET}\n" "$*"
    fi
}

find_local_clavain_source() {
    local candidate
    [[ -n "$SCRIPT_DIR" ]] || return 1
    for candidate in "$SCRIPT_DIR/os/Clavain" "$SCRIPT_DIR/os/clavain"; do
        if [[ -f "$candidate/scripts/install-codex-interverse.sh" ]]; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

# --- Uninstall ---
if [[ "$UNINSTALL" == true ]]; then
    PROBLEMS=false
    KEPT_FOR_WORKTREES=""
    # In a preview nothing is removed, so never say that it was.
    removed() { [[ "$DRY_RUN" == true ]] || success "$@"; }

    # Delete one of our own files or links. A failure must not end the run.
    drop() {
        if run rm -f "$1"; then
            return 0
        fi
        warn "Could not remove $1"
        PROBLEMS=true
        return 1
    }

    # Nothing but links is deleted. The rest moves to this folder, which is new every time.
    SAVED_NAME="${HOME}/sylveste-removed-$(date +%Y%m%d-%H%M%S)"
    SAVED_MADE=false
    # Print $1, or $1-2, $1-3 and so on: the first of these that doesn't exist yet.
    free_name() {
        local name="$1" n=1
        while [[ -e "$name" || -L "$name" ]]; do
            n=$((n + 1))
            name="$1-$n"
        done
        printf '%s' "$name"
    }
    SAVED=$(free_name "$SAVED_NAME")
    # Move $1 there, into folder $2 if given.
    move_aside() {
        local to
        # Without -p, mkdir fails for a folder that another uninstall has just made.
        until [[ "$SAVED_MADE" == true ]]; do
            if (umask 077 && mkdir "$SAVED"); then
                SAVED_MADE=true
            elif [[ -e "$SAVED" ]]; then
                SAVED=$(free_name "$SAVED_NAME")
            else
                return 1
            fi
        done
        to="$SAVED${2:+/$2}"
        mkdir -p "$to" && mv "$1" "$(free_name "$to/$(basename "$1")")"
    }
    set_aside() {
        if [[ "$DRY_RUN" == true ]]; then
            log "  ${DIM}[DRY RUN] Would move $1 to ${SAVED}${RESET}"
        elif move_aside "$1"; then
            success "Moved to ${SAVED}: $1"
        else
            warn "Could not move $1, so it stays"
            PROBLEMS=true
            return 1
        fi
    }

    # Git worktrees made from a checkout stop working when it moves.
    has_worktrees() {
        [[ ! -L "$1" && -n "$(ls -A "$1/.git/worktrees" 2>/dev/null)" ]] || return 1
        warn "Keeping $1, because it has Git worktrees. To see them: git -C $1 worktree list"
    }

    # Does file $2 have text $1? Also yes when it is there but can't be read: only a file
    # that we read to its end is known to be clean.
    may_have() {
        local status=0
        [[ -e "$2" ]] || return 1
        grep -Eq -e "$1" "$2" 2>/dev/null || status=$?
        [[ "$status" != 1 ]]
    }

    log ""
    log "${BOLD}Sylveste Uninstaller${RESET}"
    log "${DIM}Removing Clavain + Interverse components${RESET}"
    log ""

    if [[ "$DRY_RUN" != true ]]; then
        log "This removes Sylveste's plugins, programs, skill links and entries in Codex's settings."
        log "Our programs, our repositories in ~/.codex and ~/.local/share, our Codex prompts, the"
        log "generated Gemini skills and the kernel database (~/.clavain/intercore.db, with the data of the projects in your home folder) are"
        log "not deleted. They move to ${SAVED}"
        printf "${YELLOW}Continue? [y/N] ${RESET}"
        confirm=""
        if [[ -n "$SCRIPT_DIR" ]]; then
            read -r confirm || true
        else
            # Piped in: stdin was the script itself, so ask the terminal.
            { read -r confirm < /dev/tty; } 2>/dev/null || true
        fi
        if [[ "$confirm" != "y" && "$confirm" != "Y" ]]; then
            log "Aborted."
            exit 0
        fi
    fi

    # Remove Claude Code plugins
    if command -v claude &>/dev/null; then
        log "${BOLD}Removing Claude Code plugins...${RESET}"
        CLAUDE_ERRORS=""
        # Run claude quietly and remember what it said when it failed. It must not
        # read our own input, which may be the rest of a list or of this script.
        ask_claude() {
            local out
            if [[ "$DRY_RUN" == true ]]; then
                run claude "$@"
            elif ! out=$(claude "$@" < /dev/null 2>&1); then
                CLAUDE_ERRORS+="$out"$'\n'
                return 1
            fi
        }

        # Remove Clavain plugin
        if ask_claude plugin uninstall clavain@interagency-marketplace; then
            removed "Clavain plugin removed"
        else
            debug "claude could not uninstall Clavain, or it was not installed"
        fi

        # Remove companion plugins via modpack list
        CLAVAIN_DIR=$(find "${CACHE_DIR}/interagency-marketplace/clavain" -name "agent-rig.json" -exec dirname {} \; 2>/dev/null | sort -V | tail -1 || true)
        if [[ -n "$CLAVAIN_DIR" ]] && [[ -f "$CLAVAIN_DIR/agent-rig.json" ]] && command -v jq &>/dev/null; then
            while IFS= read -r plugin_src; do
                # Plugins from other marketplaces may have been there before us.
                [[ "$plugin_src" == *@interagency-marketplace ]] || continue
                if ask_claude plugin uninstall "$plugin_src"; then
                    removed "Removed $plugin_src"
                else
                    debug "Skip $plugin_src (not installed, or claude could not uninstall it)"
                fi
            done < <(jq -r '.plugins.recommended[]?.source // empty, .plugins.required[]?.source // empty' "$CLAVAIN_DIR/agent-rig.json" 2>/dev/null)
        fi

        # Remove marketplace
        if ask_claude plugin marketplace remove interagency-marketplace; then
            removed "Marketplace removed"
        else
            debug "claude could not remove the marketplace, or it was not there"
        fi

        # claude also fails for what was never installed, so only its lists tell what is left.
        if [[ "$DRY_RUN" != true ]]; then
            left=""
            if listed=$(claude plugin list < /dev/null 2>/dev/null); then
                left=$(printf '%s\n' "$listed" | grep -Eo '[[:alnum:]._-]+@interagency-marketplace' | sort -u | tr '\n' ' ' || true)
            else
                warn "'claude plugin list' failed, so we can't tell whether our plugins are gone"
                PROBLEMS=true
            fi
            if ! listed=$(claude plugin marketplace list < /dev/null 2>/dev/null); then
                warn "'claude plugin marketplace list' failed, so we can't tell whether our marketplace is gone"
                PROBLEMS=true
            elif [[ "$listed" == *interagency-marketplace* ]]; then
                left+="and the marketplace interagency-marketplace"
            fi
            if [[ -n "$left" ]]; then
                warn "Still in Claude Code: ${left#and }"
                printf '%s' "$CLAUDE_ERRORS" | tail -n 8 | sed 's/^/      /'
                PROBLEMS=true
            elif [[ "$PROBLEMS" == false ]]; then
                success "None of our plugins are left in Claude Code"
            fi
        fi
        log ""
    elif may_have '@interagency-marketplace' "${HOME}/.claude/plugins/installed_plugins.json"; then
        warn "Our Claude Code plugins stay: the claude command that removes them wasn't found"
        PROBLEMS=true
    fi

    # Remove our programs and the kernel's database
    log "${BOLD}Removing our programs...${RESET}"
    for program in "${HOME}/.local/bin/ic" "${HOME}/.local/bin/zaka" "${HOME}/.local/bin/alwe"; do
        [[ -e "$program" || -L "$program" ]] || continue
        case "$program" in
            */ic)   repo=intercore ;;
            */zaka) repo=Zaka ;;
            *)      repo=Alwe ;;
        esac
        if our_program "$program" "$repo"; then
            set_aside "$program" || true
        elif [[ -r "$program" ]]; then
            warn "Keeping $program: it isn't ours"
        else
            warn "Keeping $program: it can't be read, so we can't tell whether it is ours"
            PROBLEMS=true
        fi
    done
    for database in "${HOME}/.clavain/intercore.db"*; do
        [[ -f "$database" ]] || continue
        set_aside "$database" || true
    done
    log ""

    # Remove Codex integration
    CODEX_DIR="${CODEX_HOME:-${HOME}/.codex}"
    if [[ -d "${HOME}/.agents/skills" || -d "${HOME}/.codex" || -d "$CODEX_DIR" ]]; then
        log "${BOLD}Removing Codex integration...${RESET}"
        # Set aside the prompts that our installers wrote. They all carry this sentence,
        # but someone may have added to them.
        prompts=0
        for prompt in "$CODEX_DIR/prompts"/*.md; do
            [[ -f "$prompt" ]] || continue
            if [[ ! -r "$prompt" ]]; then
                warn "Keeping $prompt: it can't be read, so we can't tell whether it is ours"
                PROBLEMS=true
                continue
            fi
            grep -Eq 'prompt wrapper generated from (companion|Clavain) command source' "$prompt" || continue
            if [[ "$DRY_RUN" == true ]] || move_aside "$prompt" codex-prompts; then
                prompts=$((prompts + 1))
            else
                warn "Could not move $prompt, so it stays"
                PROBLEMS=true
            fi
        done
        if [[ "$DRY_RUN" == true ]]; then
            log "  ${DIM}[DRY RUN] Would move $prompts Codex prompts to ${SAVED}/codex-prompts${RESET}"
        elif [[ "$prompts" -gt 0 ]]; then
            success "Moved to ${SAVED}/codex-prompts: $prompts Codex prompts"
        fi

        # Clavain also writes into three files of Codex. Print those that may still have our
        # entries. AGENTS.md is prose: there only our own markers count, not our path.
        codex_leftovers() {
            local path='/\.codex/clavain/|/(remontoire-attention|codex-session-refresh|context-gateway)\.sh'
            if [[ -d "$CODEX_DIR" && ! -x "$CODEX_DIR" ]]; then
                printf '%s' "$CODEX_DIR (can't be opened)"
                return 0
            fi
            local found=""
            ! may_have "$path" "$CODEX_DIR/hooks.json" || found+=" $CODEX_DIR/hooks.json"
            ! may_have "BEGIN CLAVAIN|^[^#]*($path)" "$CODEX_DIR/config.toml" || found+=" $CODEX_DIR/config.toml"
            ! may_have '<!-- BEGIN CLAVAIN' "$CODEX_DIR/AGENTS.md" || found+=" $CODEX_DIR/AGENTS.md"
            printf '%s' "${found# }"
        }
        # Only Clavain's own script can take them out. Skills and prompts are done here: that
        # script would also delete prompts and stop at a skill folder that someone made.
        CODEX_PREVIEWED=false
        clean_codex_files() {
            local script="$1/scripts/install-codex.sh"
            [[ -n "$(codex_leftovers)" && -f "$script" && "$CODEX_PREVIEWED" == false ]] || return 0
            if [[ "$DRY_RUN" == true ]]; then
                CODEX_PREVIEWED=true
                log "  ${DIM}[DRY RUN] Would run bash $script uninstall --source $1${RESET}"
            elif try env AGENTS_SKILLS_DIR="$SAVED/none" CODEX_PROMPTS_DIR="$SAVED/none" \
                bash "$script" uninstall --source "$1" && [[ -z "$(codex_leftovers)" ]]; then
                success "Clavain's entries removed from Codex's hooks.json, config.toml and AGENTS.md"
            fi
        }

        # Only checkouts of our own repositories, never everything with a similar name.
        OUR_CHECKOUTS=()
        for repo_dir in "${HOME}/.codex"/*; do
            [[ -d "$repo_dir" ]] || continue
            name=$(basename "$repo_dir")
            if ! repo=$(our_repository "$repo_dir"); then
                # Other folders are none of our business, so only these names are worth a word.
                if [[ -e "$repo_dir/.git" && ( "$name" == clavain || "$name" == inter* ) ]]; then
                    warn "Keeping $repo_dir: we can't tell where it comes from, because git can't read its origin"
                    PROBLEMS=true
                elif [[ "$name" == clavain ]]; then
                    warn "Keeping $repo_dir: it isn't a Git checkout"
                fi
                continue
            elif [[ "$repo" != "$name" ]]; then
                [[ "$name" != clavain && "$name" != inter* ]] ||
                    warn "Keeping $repo_dir: it isn't a checkout of github.com/mistakeknot/$name"
                continue
            fi
            if [[ "$name" == clavain ]]; then
                clean_codex_files "$repo_dir"
                if [[ "$DRY_RUN" != true && -n "$(codex_leftovers)" ]]; then
                    # The script of an old checkout doesn't know everything that Clavain wrote.
                    log "  Updating $repo_dir, to try that again with its newest version"
                    ! try git -C "$repo_dir" pull --ff-only || clean_codex_files "$repo_dir"
                fi
                if [[ "$DRY_RUN" != true && -n "$(codex_leftovers)" ]]; then
                    warn "Keeping $repo_dir, because Codex still uses it"
                    continue
                fi
            fi
            if has_worktrees "$repo_dir"; then
                KEPT_FOR_WORKTREES+=" $repo_dir"
            elif ! set_aside "$repo_dir"; then
                continue
            fi
            OUR_CHECKOUTS+=("$repo_dir")
        done
        # Clavain may also have been installed from the checkout that this script is in.
        if source_dir=$(find_local_clavain_source); then
            clean_codex_files "$source_dir"
            OUR_CHECKOUTS+=("$source_dir")
        fi
        leftovers=$(codex_leftovers)
        if [[ "$DRY_RUN" != true && -n "$leftovers" ]]; then
            warn "Clavain's entries are still in: $leftovers"
            log "      Take them out yourself. Or update your Clavain checkout (git pull), run this there,"
            log "      and then uninstall again: bash scripts/install-codex.sh uninstall"
            PROBLEMS=true
        fi
        # Remove skill links that point into them
        links=0
        for link in "${HOME}/.agents/skills"/*; do
            [[ -L "$link" ]] || continue
            target=$(readlink "$link" 2>/dev/null || true)
            ours=false
            [[ "$target" == "$CACHE_DIR"/interagency-marketplace/* ]] && ours=true
            for repo_dir in ${OUR_CHECKOUTS[@]+"${OUR_CHECKOUTS[@]}"}; do
                [[ "$target/" == "$repo_dir"/* ]] && ours=true
            done
            if [[ "$ours" == true ]] && drop "$link"; then
                links=$((links + 1))
            fi
        done
        removed "Codex skill links removed: $links"
        log ""
    fi

    # Is link $1 a link into a checkout of ours, wherever that is?
    our_link() {
        local top
        top=$(git -C "$1/" rev-parse --show-toplevel 2>/dev/null) && [[ -n "$(our_repository "$top")" ]]
    }

    # Remove Gemini skills. Our scripts generate files in a checkout, and link to them.
    # Older versions did so in the project that the installer was started from.
    GEMINI_DIR="${GEMINI_HOME:-${GEMINI_CLI_HOME:-$HOME}/.gemini}"
    our_gemini_files() {
        grep -Eqrs -e 'Generated by scripts/gen-gemini-commands\.sh' -e '^You have activated the .* capability\.$' "$1/"
    }
    [[ ! -d "$GEMINI_DIR" ]] || log "${BOLD}Removing Gemini skills...${RESET}"
    links=0
    projects=""
    for link in "${GEMINI_SKILLS_DIR:-$GEMINI_DIR/skills}"/* "${GEMINI_COMMANDS_DIR:-$GEMINI_DIR/commands}"/*; do
        [[ -L "$link" ]] || continue
        target=$(readlink "$link" || true)
        [[ "$target" == */.gemini/generated-skills/* || "$target" == */.gemini/commands/* ]] || continue
        if our_link "$link"; then
            if drop "$link"; then links=$((links + 1)); fi
        elif our_gemini_files "$link"; then
            if drop "$link"; then links=$((links + 1)); fi
            target=$(dirname "$target")
            [[ "$projects " == *" $target "* ]] || projects+=" $target"
        elif [[ ! -e "$link" || "$target" == */generated-skills/* ]]; then
            warn "Keeping $link: we can't tell whether it is ours. It points to $target"
            PROBLEMS=true
        fi
    done
    [[ "$links" == 0 ]] || removed "Gemini links removed: $links"
    [[ -z "$projects" ]] || warn "Nothing uses these generated files any more, delete them if you like:$projects"
    if [[ -n "$(ls -A "$GEMINI_DIR/generated-skills" 2>/dev/null)" ]]; then
        if our_gemini_files "$GEMINI_DIR/generated-skills"; then
            set_aside "$GEMINI_DIR/generated-skills" || true
        else
            warn "Keeping $GEMINI_DIR/generated-skills: we can't tell whether it is ours"
            PROBLEMS=true
        fi
    fi
    [[ ! -d "$GEMINI_DIR" ]] || log ""

    # Remove Kimi integration
    if [[ -d "${HOME}/.kimi-code" ]]; then
        log "${BOLD}Removing Kimi integration...${RESET}"
        KIMI_SOURCE=""
        if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/os/Clavain/scripts/install-kimi.sh" ]]; then
            KIMI_SOURCE="$SCRIPT_DIR/os/Clavain"
        fi
        if [[ -n "$KIMI_SOURCE" ]]; then
            if [[ "$DRY_RUN" == true ]]; then
                log "  ${DIM}[DRY RUN] Would run bash ${KIMI_SOURCE}/scripts/install-kimi.sh uninstall --source ${KIMI_SOURCE}${RESET}"
            elif bash "$KIMI_SOURCE/scripts/install-kimi.sh" uninstall --source "$KIMI_SOURCE" >/dev/null 2>&1; then
                removed "Kimi integration removed"
            else
                warn "Kimi uninstall reported errors"
                PROBLEMS=true
            fi
        else
            link="${HOME}/.agents/skills/clavain"
            if [[ -L "$link" && "$(readlink "$link")" == */os/Clavain/skills* ]]; then
                if ! our_link "$link"; then
                    warn "Keeping $link: we can't tell whether it is ours. It points to $(readlink "$link")"
                    PROBLEMS=true
                elif drop "$link"; then
                    removed "Kimi skill link removed"
                fi
            fi
            if may_have 'BEGIN CLAVAIN' "${HOME}/.kimi-code/config.toml" ||
                may_have 'BEGIN CLAVAIN' "${HOME}/.kimi-code/AGENTS.md"; then
                warn "Our blocks in ~/.kimi-code stay. To remove them, run this in your Clavain checkout:"
                log "      bash scripts/install-kimi.sh uninstall"
                PROBLEMS=true
            fi
        fi
        log ""
    fi

    # Remove the copy of Sylveste that the Gemini skills come from
    SYLVESTE_DIR="${HOME}/.local/share/Sylveste"
    if [[ -n "$(ls -A "$SYLVESTE_DIR" 2>/dev/null)" && "$SCRIPT_DIR" != "$SYLVESTE_DIR" ]]; then
        if ! repo=$(our_repository "$SYLVESTE_DIR") && [[ -e "$SYLVESTE_DIR/.git" ]]; then
            warn "Keeping $SYLVESTE_DIR: we can't tell where it comes from, because git can't read its origin"
            PROBLEMS=true
        elif [[ "$repo" != sylveste ]]; then
            warn "Keeping $SYLVESTE_DIR: it isn't a checkout of github.com/mistakeknot/Sylveste"
        elif has_worktrees "$SYLVESTE_DIR"; then
            KEPT_FOR_WORKTREES+=" $SYLVESTE_DIR"
        else
            set_aside "$SYLVESTE_DIR" || true
        fi
    fi

    # Remove clavain-cli symlink
    if [[ -L "${HOME}/.local/bin/clavain-cli" && "$(readlink "${HOME}/.local/bin/clavain-cli")" == */clavain-cli* ]]; then
        if drop "${HOME}/.local/bin/clavain-cli"; then removed "clavain-cli link removed"; fi
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log "${BOLD}This was a preview. Nothing was changed.${RESET}"
        exit 0
    fi
    if [[ "$PROBLEMS" == true ]]; then
        log "${RED}✗ Sylveste is only partly uninstalled, see the warnings above.${RESET}"
    else
        log "${GREEN}✓ Sylveste uninstalled.${RESET}"
    fi
    [[ "$SAVED_MADE" == false ]] || log "  Moved, not deleted: ${SAVED}. Delete it when you don't need it any more."
    log ""
    log "  Remaining (not removed automatically):"
    log "  - Beads data in .beads/ directories (project-specific)"
    log "  - Claude Code settings in ~/.claude/ (shared with other plugins)"
    log "  - Kernel data in .clavain/ directories of your projects"
    log "  - Plugins from other marketplaces, and folders in ~/.codex that aren't ours"
    [[ -z "$KEPT_FOR_WORKTREES" ]] || log "  - Repositories that your Git worktrees need:$KEPT_FOR_WORKTREES"
    [[ ! -d "${CODEX_HOME:-${HOME}/.codex}/.clavain-backups" ]] || log "  - Backups of Codex's settings in ${CODEX_HOME:-~/.codex}/.clavain-backups"
    log "  - Go toolchain"
    log ""
    [[ "$PROBLEMS" == false ]] || exit 1
    exit 0
fi

# --- Prerequisites ---
log ""
if [[ "$UPDATE_ONLY" == true ]]; then
    log "${BOLD}Sylveste Updater${RESET}"
    log "${DIM}Updating Clavain + Interverse to latest${RESET}"
else
    log "${BOLD}Sylveste Installer${RESET}"
    log "${DIM}Clavain + Interverse plugin ecosystem${RESET}"
fi
log ""

log "${BOLD}Checking prerequisites...${RESET}"

# claude CLI (OPTIONAL for core/companion, REQUIRED for Claude plugins)
if command -v claude &>/dev/null; then
    success "claude CLI found"
    debug "$(command -v claude)"
    HAS_CLAUDE=true
else
    warn "claude CLI not found"
    log "  Claude Code is required for Claude plugins. Install: ${BLUE}https://claude.ai/download${RESET}"
    HAS_CLAUDE=false
fi

# jq (REQUIRED)
if command -v jq &>/dev/null; then
    success "jq found"
    debug "$(command -v jq)"
else
    fail "jq not found"
    log "  jq is required. Install: ${BLUE}https://jqlang.github.io/jq/download/${RESET}"
    exit 1
fi

# go (REQUIRED, builds intercore kernel)
if command -v go &>/dev/null; then
    # GOTOOLCHAIN=local: otherwise Go may download the version that a go.mod in
    # the current directory asks for, and fail if it can't.
    go_ver=$(GOTOOLCHAIN=local go version | grep -Eo 'go[0-9]+\.[0-9]+' | head -1 | sed 's/go//' || true)
    if [[ -z "$go_ver" ]]; then
        fail "go was found, but 'go version' doesn't work"
        log "  Reinstall Go: ${BLUE}https://go.dev/dl/${RESET}"
        exit 1
    fi
    at_least() { [[ "${1%%.*}" -gt 1 || "${1#*.}" -ge "$2" ]]; }
    # The kernel and clavain-cli need Go 1.25. Since 1.21, GOTOOLCHAIN decides which version
    # builds them: "go1.24.1" means that one even if a newer one is installed, and "auto" or
    # "go1.24.1+auto" lets Go download what a build asks for.
    go_setting=local
    if at_least "$go_ver" 21; then
        go_setting="${GOTOOLCHAIN:-$(cd / && go env GOTOOLCHAIN 2>/dev/null || true)}"
    fi
    go_used="$go_ver"
    if [[ "$go_setting" =~ ^go([0-9]+\.[0-9]+) ]]; then
        go_used="${BASH_REMATCH[1]}"
    fi
    if at_least "$go_used" 25; then
        success "go ${go_used} found (>= 1.25)"
    elif [[ "$go_setting" == *auto ]]; then
        success "go ${go_used} found (Go will download version 1.25 for the build)"
    else
        fail "go ${go_used} found but >= 1.25 required"
        [[ "$go_used" == "$go_ver" ]] || log "  Go ${go_ver} is installed, but the setting GOTOOLCHAIN=${go_setting} selects another version."
        log "  Update Go: ${BLUE}https://go.dev/dl/${RESET}"
        exit 1
    fi
else
    fail "go not found"
    log "  Go >= 1.25 is required to build the intercore kernel."
    log "  Install: ${BLUE}https://go.dev/dl/${RESET}"
    exit 1
fi

# git (WARN)
if command -v git &>/dev/null; then
    success "git found"
    debug "$(command -v git)"
else
    warn "git not found. Without it the kernel source can't be downloaded."
fi

# bd / Beads CLI (OPTIONAL)
if command -v bd &>/dev/null; then
    success "bd (Beads CLI) found"
    debug "$(command -v bd)"
else
    warn "Beads CLI (bd) not found. Install with: go install github.com/steveyegge/beads/cmd/bd@latest"
fi

log ""

# --- Installation ---
if [[ "$DRY_RUN" == true ]]; then
    log "${BOLD}Preview of the steps (nothing will be changed)...${RESET}"
else
    log "${BOLD}Installing...${RESET}"
fi

# Sets PLUGIN and PLUGIN_WHY. A failure here must not stop the kernel build.
install_claude_plugins() {
    # Step 0: Fix a stale path of our own marketplace
    # Claude Code stores the absolute path when a marketplace is added. If $HOME
    # has changed since, updating fails on a folder that isn't there. Never touch
    # other marketplaces, or ours if the folder exists (added from a checkout).
    local known="${HOME}/.claude/plugins/known_marketplaces.json"
    local wanted="${HOME}/.claude/plugins/marketplaces/interagency-marketplace"
    local current=""
    if [[ -f "$known" ]]; then
        current=$(jq -r '.["interagency-marketplace"].installLocation // empty' "$known" 2>/dev/null) ||
            warn "Could not read $known, leaving it as it is"
    fi
    if [[ -n "$current" && "$current" != "$wanted" && ! -d "$current" ]]; then
        if [[ "$DRY_RUN" == true ]]; then
            log "  ${DIM}[DRY RUN] Would fix the path of interagency-marketplace in $known${RESET}"
        elif [[ -L "$known" ]]; then
            warn "The path of interagency-marketplace is out of date in $known. That file is a link, so please correct it yourself"
        elif jq --arg path "$wanted" '.["interagency-marketplace"].installLocation = $path' "$known" > "${known}.tmp" &&
            mv "${known}.tmp" "$known"; then
            success "Fixed the path of interagency-marketplace"
        else
            rm -f "${known}.tmp"
            warn "Could not fix the path of interagency-marketplace"
        fi
    fi

    # Step 0c: Remove stale plugin cache entries for plugins that moved
    # interserve was converted from marketplace plugin to Clavain skill — stale cache causes plugin-not-found errors
    STALE_PLUGINS=(interserve)
    for sp in "${STALE_PLUGINS[@]}"; do
        STALE_DIR="${CACHE_DIR}/interagency-marketplace/${sp}"
        if [[ -d "$STALE_DIR" ]]; then
            log "  Removing stale plugin cache: $sp"
            if [[ "$DRY_RUN" == true ]]; then
                log "  ${DIM}[DRY RUN] Would remove $STALE_DIR${RESET}"
            else
                if rm -rf "$STALE_DIR"; then
                    success "Removed stale plugin: $sp"
                else
                    warn "Could not remove $STALE_DIR"
                fi
            fi
        fi
    done

    # Step 1: Add marketplace
    log "  Adding interagency-marketplace..."
    if MARKET_OUT=$(run claude plugin marketplace add mistakeknot/interagency-marketplace 2>&1); then
        [[ "$DRY_RUN" != true ]] && success "Marketplace added" || true
    else
        if echo "$MARKET_OUT" | grep -qi "already"; then
            [[ "$DRY_RUN" != true ]] && success "Marketplace already added" || true
        else
            fail "Marketplace add failed:"
            log "  $MARKET_OUT"
            PLUGIN_WHY="the plugin marketplace could not be added"
            return 0
        fi
    fi

    # Step 1b: Update marketplace (ensures latest plugin versions)
    log "  Updating marketplace..."
    if run claude plugin marketplace update interagency-marketplace 2>&1; then
        [[ "$DRY_RUN" != true ]] && success "Marketplace updated" || true
    else
        warn "Marketplace update returned non-zero (continuing with cached version)"
    fi

    # Step 2: Install Clavain
    log "  Installing Clavain..."
    if INSTALL_OUT=$(run claude plugin install clavain@interagency-marketplace 2>&1); then
        PLUGIN=installed
    else
        if echo "$INSTALL_OUT" | grep -qi "already"; then
            PLUGIN=present
        else
            fail "Clavain install failed:"
            log "  $INSTALL_OUT"
            PLUGIN_WHY="'claude plugin install' failed"
            return 0
        fi
    fi

    # Believe Claude Code's own list, not the exit code of the install command.
    if [[ "$DRY_RUN" != true ]]; then
        local listed
        if ! listed=$(claude plugin list < /dev/null 2>/dev/null); then
            PLUGIN=failed
            PLUGIN_WHY="'claude plugin list' failed, so we can't tell whether it is there"
            fail "'claude plugin list' failed"
            return 0
        fi
        if [[ "$listed" == *clavain@interagency-marketplace* ]]; then
            success "Clavain is in 'claude plugin list'"
            # Its entry ends at the next empty line and has a line "Status: ... disabled".
            listed=$(printf '%s\n' "$listed" | sed -n '/clavain@interagency-marketplace/,/^[[:space:]]*$/p')
            if [[ "$listed" == *disabled* && "$listed" != *enabled* ]]; then
                PLUGIN_OFF=true
                PLUGIN_WHY="it is turned off"
            fi
        else
            PLUGIN=failed
            PLUGIN_WHY="it is missing from 'claude plugin list'"
            fail "Clavain is missing from 'claude plugin list'"
            return 0
        fi
    fi

    # Step 3: Install Interverse companion plugins
    CLAVAIN_DIR=$(find "${CACHE_DIR}/interagency-marketplace/clavain" -name "agent-rig.json" -exec dirname {} \; 2>/dev/null | sort -V | tail -1 || true)
    MODPACK="${CLAVAIN_DIR}/scripts/modpack-install.sh"

    if [[ -n "$CLAVAIN_DIR" ]] && [[ -f "$MODPACK" ]]; then
        log ""
        log "${BOLD}Installing Interverse companion plugins...${RESET}"
        if [[ "$DRY_RUN" == true ]]; then
            log "  ${DIM}[DRY RUN] Would run bash $MODPACK${RESET}"
            DISABLED=$(jq -r '[.plugins.hard_conflicts[]?.source] | join(" ")' "$CLAVAIN_DIR/agent-rig.json" 2>/dev/null || true)
            [[ -z "$DISABLED" ]] || warn "Would turn these off if you have them, because they clash with Clavain: $DISABLED"
            return 0
        fi
        MODPACK_FLAGS=""
        [[ "$VERBOSE" != true ]] && MODPACK_FLAGS="--quiet"
        COMPANIONS=failed

        # JSON is on stdout (multi-line); jq -e fails when the lists aren't there.
        if ! MODPACK_OUT=$(bash "$MODPACK" $MODPACK_FLAGS 2>/dev/null); then
            warn "Their installer reported errors"
            COMPANIONS_WHY="their installer reported errors"
            [[ "$VERBOSE" == true ]] && log "  $MODPACK_OUT"
        elif ! N_FAILED=$(printf '%s' "$MODPACK_OUT" | jq -e '.failed | arrays | length' 2>/dev/null); then
            warn "Their installer didn't say what it did"
            COMPANIONS_WHY="their installer didn't say what it did"
        else
            N_INSTALLED=$(printf '%s' "$MODPACK_OUT" | jq -r '.installed | length' 2>/dev/null || echo "?")
            N_PRESENT=$(printf '%s' "$MODPACK_OUT" | jq -r '.already_present | length' 2>/dev/null || echo "?")
            N_OPTIONAL=$(printf '%s' "$MODPACK_OUT" | jq -r '.optional_available | length' 2>/dev/null || echo "0")
            success "Installed ${N_INSTALLED} new plugins (${N_PRESENT} already present)"
            if [[ "$N_FAILED" == 0 ]]; then
                COMPANIONS=installed
            else
                warn "${N_FAILED} plugins failed to install"
                COMPANIONS_WHY="${N_FAILED} of them failed to install"
                printf '%s' "$MODPACK_OUT" | jq -r '.failed[]' 2>/dev/null | while read -r p; do
                    warn "  Failed: $p"
                done
            fi

            if [[ "$N_OPTIONAL" != "0" ]] && [[ "$N_OPTIONAL" != "null" ]]; then
                log "  ${DIM}${N_OPTIONAL} optional plugins available. Run /clavain:setup in Claude Code to browse and install them.${RESET}"
            fi
        fi
        # The companion installer turns off plugins that clash with Clavain.
        DISABLED=$(printf '%s' "$MODPACK_OUT" | jq -r '(.disabled // []) | join(" ")' 2>/dev/null || true)
    elif [[ -n "$CLAVAIN_DIR" ]]; then
        warn "Modpack install script not found at $MODPACK"
        COMPANIONS_WHY="their installer was not found"
        warn "Run /clavain:setup in Claude Code to install companion plugins"
    elif [[ "$DRY_RUN" != true ]]; then
        warn "Clavain install directory not found in cache"
        warn "Run /clavain:setup in Claude Code to install companion plugins"
        COMPANIONS_WHY="the Clavain files were not found"
    fi

    log ""
    return 0
}

if [[ "$HAS_CLAUDE" == true ]]; then
    # "|| true" also turns off "set -e" inside: only the checks in there decide.
    install_claude_plugins || true
else
    PLUGIN=skipped
    PLUGIN_WHY="Claude Code was not found"
fi

# Step 4: Build intercore kernel (ic)
HAD_KERNEL=false
our_program "$IC_BIN" intercore && HAD_KERNEL=true
log "  Building intercore kernel (ic)..."

# Determine source directory
IC_SRC=""
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/core/intercore/cmd/ic/main.go" ]]; then
    IC_SRC="$SCRIPT_DIR/core/intercore"
fi

# Is there something else at the place $1 where our program from repository $2 must go?
taken() { [[ -e "$1" || -L "$1" ]] && ! our_program "$1" "$2"; }

if taken "$IC_BIN" intercore; then
    KERNEL_WHY="$IC_BIN is another program. Move or rename it, and run this again"
    fail "$KERNEL_WHY"
    IC_SRC=""
elif ! run mkdir -p "${HOME}/.local/bin"; then
    KERNEL_WHY="there is no folder ~/.local/bin, and it could not be made"
    fail "Could not make ${HOME}/.local/bin"
    IC_SRC=""
elif [[ -z "$IC_SRC" && "$DRY_RUN" == true ]]; then
    log "  ${DIM}[DRY RUN] Would clone https://github.com/mistakeknot/intercore.git to a temporary folder${RESET}"
    IC_SRC="<temporary folder>/intercore"
elif [[ -z "$IC_SRC" ]]; then
    # Curl-pipe mode: clone intercore repo directly
    IC_TMPDIR=$(mktemp -d || true)
    [[ -z "$IC_TMPDIR" ]] || trap 'rm -rf "$IC_TMPDIR"' EXIT
    log "    Cloning intercore source..."
    if [[ -z "$IC_TMPDIR" ]]; then
        fail "Could not make a temporary folder"
        KERNEL_WHY="there was no temporary folder for its source"
    elif try git clone --depth=1 https://github.com/mistakeknot/intercore.git "$IC_TMPDIR/intercore"; then
        IC_SRC="$IC_TMPDIR/intercore"
    else
        fail "Could not download the kernel source"
        KERNEL_WHY="its source could not be downloaded"
    fi
fi

if [[ -n "$IC_SRC" ]]; then
    if [[ "$DRY_RUN" == true ]]; then
        run go build -C "$IC_SRC" -mod=readonly -o "$IC_BIN" ./cmd/ic
    elif ! try go build -C "$IC_SRC" -mod=readonly -o "$IC_BIN" ./cmd/ic; then
        fail "ic build failed"
        KERNEL_WHY="the build failed"
    else
        # Projects inside the home folder can share this database. Others need their
        # own, which the next steps say.
        # Never create one in the current directory: that is somebody's project.
        if (cd "$HOME" && try "$IC_BIN" init); then
            success "ic database ready in ~/.clavain"
        else
            warn "ic init returned non-zero (may already be initialized, continuing)"
        fi

        # Installed means that the new program runs, not only that it was built.
        if (cd "$HOME" && "$IC_BIN" health) >/dev/null 2>&1; then
            KERNEL=installed
            success "ic built, health check passed"
        elif "$IC_BIN" version >/dev/null 2>&1; then
            KERNEL=installed
            KERNEL_WHY="its health check failed: run 'ic health' to see why"
            warn "ic built and it runs, but its health check failed"
        else
            KERNEL_WHY="it was built but does not run"
            fail "ic was built but does not run"
        fi
    fi
fi

# An older kernel may still be there after a failed download or build.
if [[ "$DRY_RUN" != true && "$KERNEL" == failed && "$HAD_KERNEL" == true ]] && "$IC_BIN" version >/dev/null 2>&1; then
    KERNEL_WHY="$KERNEL_WHY; the copy from an earlier install still runs"
fi

# --- Zaka + Alwe (agent steering and observation) ---
# Same pattern as ic: build from the local checkout when present.
for tool in Zaka Alwe; do
    lc=$(echo "$tool" | tr '[:upper:]' '[:lower:]')
    SRC=""
    if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/os/$tool/cmd/$lc/main.go" ]]; then
        SRC="$SCRIPT_DIR/os/$tool"
    fi

    if [[ -z "$SRC" ]]; then
        warn "Skipping $lc build (source not available). Install later with: go install github.com/mistakeknot/$tool/cmd/$lc@latest"
        continue
    fi

    if taken "${HOME}/.local/bin/$lc" "$tool"; then
        warn "Skipping $lc, because ${HOME}/.local/bin/$lc is another program"
    elif run go build -C "$SRC" -mod=readonly -o "${HOME}/.local/bin/$lc" ./cmd/$lc; then
        [[ "$DRY_RUN" != true ]] && success "$lc built and installed to ~/.local/bin/$lc" || true
    else
        warn "$lc build failed — continuing (non-fatal). Try manually: go build -C $SRC -o ~/.local/bin/$lc ./cmd/$lc"
    fi
done

log ""

# --- Codex CLI (optional) ---
if command -v codex &>/dev/null; then
    log "${BOLD}Codex CLI detected: Codex skills${RESET}"

    # Determine Clavain source for the interverse installer
    CODEX_SOURCE=""
    if LOCAL_CLAVAIN_SOURCE="$(find_local_clavain_source)"; then
        CODEX_SOURCE="$LOCAL_CLAVAIN_SOURCE"
    elif [[ -n "${CLAVAIN_DIR:-}" ]] && [[ -f "$CLAVAIN_DIR/scripts/install-codex-interverse.sh" ]]; then
        CODEX_SOURCE="$CLAVAIN_DIR"
    elif command -v git &>/dev/null && fetch_checkout Clavain "${HOME}/.codex/clavain"; then
        if [[ -f "${HOME}/.codex/clavain/scripts/install-codex-interverse.sh" ]]; then
            CODEX_SOURCE="${HOME}/.codex/clavain"
        fi
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would install Codex skills via install-codex-interverse.sh${RESET}"
    elif [[ -z "$CODEX_SOURCE" ]]; then
        CODEX=failed CODEX_WHY="their installer could not be downloaded"
        fail "Codex skill installer not found"
    elif ! in_dir "$CODEX_SOURCE" bash "$CODEX_SOURCE/scripts/install-codex-interverse.sh" install --source "$CODEX_SOURCE" 2>&1; then
        CODEX=failed CODEX_WHY="their installer failed"
        fail "Codex skill install failed"
        log "  Re-run manually: ${BLUE}bash \"$CODEX_SOURCE/scripts/install-codex-interverse.sh\" install --source \"$CODEX_SOURCE\"${RESET}"
    elif REPORT=$(in_dir "$CODEX_SOURCE" bash "$CODEX_SOURCE/scripts/install-codex-interverse.sh" doctor --json --source "$CODEX_SOURCE" 2>/dev/null); then
        CODEX=installed
        success "Codex skills installed (Clavain + companions), doctor passed"
    elif jq -e '.interverse_companions.status == "ok" and (.clavain.issues | length > 0 and all(contains("tldrs")))' \
        <<< "$REPORT" &>/dev/null; then
        # A tool of its own that hardly any newcomer has. Clavain works without it.
        CODEX=installed CODEX_WHY="without the optional program tldrs, so Clavain adds no code summaries to your prompts"
        warn "The optional program tldrs was not found, or it is not one that Clavain can use"
    else
        CODEX=failed CODEX_WHY="they were installed, but their check found problems"
        fail "Codex doctor reported issues after install"
        jq -er '.clavain.issues[] | "      " + .' <<< "$REPORT" 2>/dev/null ||
            try in_dir "$CODEX_SOURCE" bash "$CODEX_SOURCE/scripts/install-codex-interverse.sh" doctor --source "$CODEX_SOURCE" || true
        log "  Re-run manually: ${BLUE}bash \"$CODEX_SOURCE/scripts/install-codex-interverse.sh\" doctor --source \"$CODEX_SOURCE\"${RESET}"
    fi
    log ""
else
    debug "Codex CLI not found, skipping Codex skill setup"
fi

# --- Gemini CLI (optional) ---
if command -v gemini &>/dev/null; then
    log "${BOLD}Gemini CLI detected: Gemini skills${RESET}"
    GEMINI_SOURCE=""

    if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/scripts/install-gemini-interverse.sh" ]]; then
        GEMINI_SOURCE="$SCRIPT_DIR"
    elif command -v git &>/dev/null && fetch_checkout Sylveste "${HOME}/.local/share/Sylveste"; then
        if [[ -f "${HOME}/.local/share/Sylveste/scripts/install-gemini-interverse.sh" ]]; then
            GEMINI_SOURCE="${HOME}/.local/share/Sylveste"
        fi
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would install Gemini skills via install-gemini-interverse.sh${RESET}"
    elif [[ -z "$GEMINI_SOURCE" ]]; then
        GEMINI=failed GEMINI_WHY="their installer could not be downloaded"
        warn "Gemini skill installer not found"
    elif grep -q 'rm -rf "$agents_skill_path"' "$GEMINI_SOURCE/scripts/install-gemini-interverse.sh"; then
        # Versions up to December 2026 delete skills in ~/.agents/skills, whoever made them.
        GEMINI=failed GEMINI_WHY="$GEMINI_SOURCE is out of date, and could not be updated"
        warn "Not running the old Gemini installer, because it can delete skills of yours"
    elif GEMINI_OUT=$(in_dir "$GEMINI_SOURCE" bash "$GEMINI_SOURCE/scripts/install-gemini-interverse.sh" install 2>&1); then
        GEMINI=installed
        success "Gemini skills generated and linked globally"
        if [[ "$GEMINI_OUT" == *"Kept "* ]]; then
            GEMINI_WHY="without those whose name you already use"
            printf '%s\n' "$GEMINI_OUT" | grep '^Kept ' | sed 's/^/      /'
        fi
    else
        GEMINI=failed GEMINI_WHY="their installer failed"
        printf '%s\n' "$GEMINI_OUT" | tail -n 8 | sed 's/^/      /'
        warn "Gemini skill install had errors"
    fi
    log ""
else
    debug "Gemini CLI not found, skipping Gemini skill setup"
fi

# --- Kimi Code CLI (optional) ---
if command -v kimi &>/dev/null; then
    log "${BOLD}Kimi Code CLI detected: Kimi integration${RESET}"
    KIMI_SOURCE=""

    if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/os/Clavain/scripts/install-kimi.sh" ]]; then
        KIMI_SOURCE="$SCRIPT_DIR/os/Clavain"
    fi

    if [[ -z "$KIMI_SOURCE" ]]; then
        # Its installer is in Clavain, which is a repository of its own.
        KIMI_WHY="this needs a checkout with os/Clavain in it"
        warn "Skipping Kimi, because $KIMI_WHY"
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would install Kimi integration via install-kimi.sh${RESET}"
    elif ! in_dir "$KIMI_SOURCE" bash "$KIMI_SOURCE/scripts/install-kimi.sh" install --source "$KIMI_SOURCE" 2>&1; then
        KIMI=failed KIMI_WHY="its installer failed"
        warn "Kimi integration install failed"
        log "  Re-run manually: ${BLUE}bash \"$KIMI_SOURCE/scripts/install-kimi.sh\" install --source \"$KIMI_SOURCE\"${RESET}"
    elif ! try in_dir "$KIMI_SOURCE" bash "$KIMI_SOURCE/scripts/install-kimi.sh" doctor --source "$KIMI_SOURCE"; then
        KIMI=failed KIMI_WHY="it was installed, but its check found problems"
        warn "Kimi doctor reported issues after install"
        log "  Re-run manually: ${BLUE}bash \"$KIMI_SOURCE/scripts/install-kimi.sh\" doctor --source \"$KIMI_SOURCE\"${RESET}"
    else
        KIMI=installed
        success "Kimi integration installed (skills, MCP, hooks), doctor passed"
    fi
    log ""
else
    debug "Kimi Code CLI not found, skipping Kimi setup"
fi

# --- Result ---
if [[ "$DRY_RUN" == true ]]; then
    log "${BOLD}This was a preview. Nothing was changed.${RESET}"
    log ""
    exit 0
fi

# One line per part: its name, how it ended and why.
report() {
    local name="$1" state="$2" why="$3"
    case "$state" in
        installed) success "$name: installed${why:+, but $why}" ;;
        present)   success "$name: already there${why:+, but $why}" ;;
        skipped)   warn "$name: not installed${why:+, because $why}" ;;
        *)         fail "$name: failed${why:+, $why}" ;;
    esac
}

log "${BOLD}Result${RESET}"
report "Kernel (ic)" "$KERNEL" "$KERNEL_WHY"
report "Clavain plugin" "$PLUGIN" "$PLUGIN_WHY"
[[ -z "$COMPANIONS_WHY" ]] || warn "Companion plugins: incomplete, $COMPANIONS_WHY"
[[ -z "$DISABLED" ]] || warn "Turned off, because they clash with Clavain: $DISABLED"
[[ "$CODEX" == skipped ]] || report "Codex skills" "$CODEX" "$CODEX_WHY"
[[ "$GEMINI" == skipped ]] || report "Gemini skills" "$GEMINI" "$GEMINI_WHY"
[[ "$KIMI" == skipped && -z "$KIMI_WHY" ]] || report "Kimi integration" "$KIMI" "$KIMI_WHY"
log ""

STATUS=0
if [[ "$KERNEL" == failed || "$PLUGIN" == failed || "$COMPANIONS" == failed || "$CODEX" == failed ||
    "$GEMINI" == failed || "$KIMI" == failed ]]; then
    STATUS=1
fi
if [[ "$STATUS" == 0 && "$PLUGIN" == skipped ]]; then
    log "${YELLOW}Installed without the Clavain plugin, which needs Claude Code.${RESET}"
elif [[ "$STATUS" == 0 && ( -n "$COMPANIONS_WHY" || "$PLUGIN_OFF" == true ) ]]; then
    log "${GREEN}✓ Sylveste is installed,${RESET} except for the parts marked above."
elif [[ "$STATUS" == 0 ]]; then
    log "${GREEN}✓ Sylveste is installed.${RESET}"
elif [[ "$KERNEL $PLUGIN $CODEX $GEMINI $KIMI" == *installed* || "$PLUGIN" == present ]]; then
    log "${RED}✗ Sylveste is only partly installed.${RESET}"
else
    log "${RED}✗ Sylveste was not installed.${RESET}"
fi

# --- Next steps ---
log ""
log "${BOLD}Next steps:${RESET}"
if [[ "$KERNEL" == failed ]]; then
    log "  - Kernel: fix the error shown above, then run this installer again."
elif [[ ":$PATH:" != *":${HOME}/.local/bin:"* ]]; then
    log "  - Put ~/.local/bin on your PATH:  ${BLUE}export PATH=\"\$HOME/.local/bin:\$PATH\"${RESET}"
fi
case "$PLUGIN" in
    skipped) log "  - Clavain: install Claude Code (${BLUE}https://claude.ai/download${RESET}), then run this installer again." ;;
    failed)  log "  - Clavain: fix the error shown above, then run this installer again." ;;
    *)
        [[ "$PLUGIN_OFF" == false ]] ||
            log "  - Turn Clavain on:                  ${BLUE}claude plugin enable clavain@interagency-marketplace${RESET}"
        log "  - Open Claude Code in any project:  ${BLUE}claude${RESET}"
        log "  - Finish the companion plugins:     ${BLUE}/clavain:setup${RESET}"
        log "  - Start working:                    ${BLUE}/clavain:route${RESET}"
        ;;
esac
if [[ "$KERNEL" == installed ]]; then
    log "  - Projects outside your home folder: run ${BLUE}ic init${RESET} in each, to create its kernel database."
fi
if [[ "$HAD_KERNEL" == true && "$KERNEL" == installed ]]; then
    log "  - Projects with their own .clavain folder: run ${BLUE}ic init${RESET} there to update it."
fi
[[ -z "$DISABLED" ]] || log "  - To turn a plugin back on:         ${BLUE}claude plugin enable <name>${RESET}"
GUIDES="https://github.com/mistakeknot/Sylveste/blob/main/docs"
case "$CODEX" in
    installed) log "  - Codex: restart it to load the skills.  ${BLUE}${GUIDES}/guide-codex-setup.md${RESET}" ;;
    failed)    log "  - Codex: see ${BLUE}${GUIDES}/guide-codex-setup.md${RESET}" ;;
esac
case "$GEMINI" in
    installed|failed) log "  - Gemini: see ${BLUE}${GUIDES}/guide-gemini-setup.md${RESET}" ;;
esac
case "$KIMI${KIMI_WHY:+ $KIMI_WHY}" in
    installed) log "  - Kimi: restart it to load the skills." ;;
    *\ *)      log "  - Kimi: see ${BLUE}${GUIDES}/guide-kimi-host.md${RESET}" ;;
esac
log "  - Guide: ${BLUE}${GUIDES}/guide-full-setup.md${RESET}"
log ""
exit "$STATUS"

}
