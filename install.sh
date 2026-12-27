#!/usr/bin/env bash
# install.sh -- Curl-fetchable installer for Sylveste (Clavain + Interverse)
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/mistakeknot/Sylveste/main/install.sh | bash
#   bash install.sh [--help] [--dry-run] [--verbose] [--update] [--uninstall] [--agency=<name>]
#
# Everything that this script downloads or builds goes into one folder of its own,
# ~/.local/share/sylveste-installer. It uses no other copy of our repositories, and it
# doesn't replace, move or delete anything that it finds elsewhere. Plugins are the
# business of Claude Code, and the settings of Codex that of Clavain's own installer.

set -euo pipefail

# The braces make bash read the whole script before it runs anything. Piped from
# curl, a cut-off download then does nothing, and no command can read the rest
# of the script as its own input.
{

DRY_RUN=false

# Set inside a Git hook, for example. They would make every git below use that repository.
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE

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
run() {
    if [[ "$DRY_RUN" == true ]]; then
        printf "${DIM}  [DRY RUN] %s${RESET}\n" "$*"
        return 0
    fi
    "$@"
}
# Run a command quietly. If it fails, show the last lines it printed.
try() {
    local out
    if out=$("$@" 2>&1); then
        return 0
    fi
    printf '%s\n' "$out" | tail -n 8 | sed 's/^/      /'
    return 1
}

# --- State ---
VERBOSE=false
UPDATE_ONLY=false
UNINSTALL=false
KEEP_MARKETPLACE=false
AGENCY=""
MARKET=interagency-marketplace
CACHE_DIR="${HOME}/.claude/plugins/cache/$MARKET"
CODEX_DIR="${CODEX_HOME:-${HOME}/.codex}"
GUIDES="https://github.com/mistakeknot/Sylveste/blob/main/docs"

# Our own folder. The mark in it says that this script made it.
OWN="${HOME}/.local/share/sylveste-installer"
MARK="$OWN/made-by-sylveste-install.sh"
BIN="${HOME}/.local/bin"
# For a folder in there without a working .git, git must not use a repository further up,
# such as a home folder that is one. This also holds for the installers that we start.
export GIT_CEILING_DIRECTORIES="$OWN"

# What this run really did. Each part ends as installed, present, failed or skipped.
KERNEL=failed   KERNEL_WHY=""
PLUGIN=failed   PLUGIN_WHY=""  PLUGIN_OFF=false
COMPANIONS=skipped  COMPANIONS_WHY=""
DISABLED=""
CODEX=skipped   CODEX_WHY=""
GEMINI=skipped  GEMINI_WHY=""  OLD_LINKS=""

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
  --update      Update an existing installation (does the same as an install)
  --uninstall   Remove our Claude Code plugins, and list everything else with the
                command that removes it (asks first)
  --keep-marketplace  With --uninstall: leave our plugin marketplace in Claude Code
  --agency=NAME Explicitly install one discovered first-class agency and exit

Downloads and programs go to ~/.local/share/sylveste-installer.

Prerequisites:
  Required: jq, git, Go 1.25+ (builds the ic kernel; Go 1.21-1.24 also works
            when it may download the newer version itself)
  Optional: Claude Code CLI, Codex CLI, Gemini CLI, Beads CLI (bd)

Go is required because the intercore kernel (ic) is a Go program that is built
from source during installation. Install Go from https://go.dev/dl/
USAGE
            exit 0
            ;;
        --dry-run) DRY_RUN=true ;;
        --verbose) VERBOSE=true ;;
        --update) UPDATE_ONLY=true ;;
        --uninstall) UNINSTALL=true ;;
        --keep-marketplace) KEEP_MARKETPLACE=true ;;
        --agency=*)
            AGENCY=${arg#*=}
            if [[ -z "$AGENCY" ]]; then
                fail "--agency requires a name"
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
        fail "--agency cannot be combined with --uninstall"
        exit 1
    fi
    # Only from the folder this script is in, whatever the current directory is: that may
    # be somebody else's project.
    if [[ -z "${BASH_SOURCE[0]:-}" || ! -f "${BASH_SOURCE[0]}" ]]; then
        fail "--agency needs a Sylveste checkout: clone the repository and run install.sh from there"
        exit 1
    fi
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    AGENCY_ARGS=(--root "${SYLVESTE_ROOT:-$SCRIPT_DIR}" install "$AGENCY")
    [[ "$DRY_RUN" == true ]] && AGENCY_ARGS+=(--dry-run)
    exec python3 "$SCRIPT_DIR/scripts/interverse_agency.py" "${AGENCY_ARGS[@]}"
fi

debug() {
    if [[ "$VERBOSE" == true ]]; then
        printf "${DIM}  [debug] %s${RESET}\n" "$*"
    fi
}

# The folder of the newest Clavain that Claude Code has downloaded. Empty when there is none.
clavain_plugin() {
    find "$CACHE_DIR/clavain" -name agent-rig.json -exec dirname {} \; 2>/dev/null | sort -V | tail -1 || true
}

# Earlier versions linked Gemini's skills and commands into their own folder. With "command",
# print the command that removes those links, or nothing when there are none. Else list them.
old_gemini_links() {
    local folder folders=() home="${GEMINI_HOME:-${GEMINI_CLI_HOME:-$HOME}/.gemini}"
    local wanted=(-maxdepth 1 -type l "(" -lname "*/.local/share/Sylveste/.gemini/*" -o -lname "*/.local/share/Demarch/.gemini/*" ")")
    for folder in "${GEMINI_SKILLS_DIR:-$home/skills}" "${GEMINI_COMMANDS_DIR:-$home/commands}"; do
        [[ -z "$(find -H "$folder" "${wanted[@]}" 2>/dev/null)" ]] || folders+=("$folder")
    done
    [[ ${#folders[@]} -gt 0 ]] || return 0
    if [[ "${1:-}" == command ]]; then
        printf 'find -H'
        printf ' %q' "${folders[@]}" "${wanted[@]}"
        printf ' -exec rm {} +\n'
    else
        find -H "${folders[@]}" "${wanted[@]}"
    fi
}

# --- Uninstall ---
if [[ "$UNINSTALL" == true ]]; then
    log ""
    log "${BOLD}Sylveste Uninstaller${RESET}"
    log ""
    log "This removes our plugins from Claude Code. It doesn't delete anything else, but"
    log "lists what may be left with the command that removes it."
    if [[ "$DRY_RUN" != true ]]; then
        printf "${YELLOW}Continue? [y/N] ${RESET}"
        confirm=""
        if [[ -n "${BASH_SOURCE[0]:-}" ]]; then
            read -r confirm || true
        else
            # Piped in: stdin was the script itself, so ask the terminal.
            { read -r confirm < /dev/tty; } 2>/dev/null || true
        fi
        if [[ "$confirm" != "y" && "$confirm" != "Y" ]]; then
            log ""
            log "Nothing was changed."
            exit 0
        fi
    fi
    log ""

    log "${BOLD}Claude Code plugins${RESET}"
    PROBLEMS=false
    # Print those of our plugins that Claude Code lists, one per line.
    our_plugins() {
        local listed
        listed=$(claude plugin list < /dev/null 2>/dev/null) || return 1
        printf '%s\n' "$listed" | grep -Eo "[[:alnum:]._-]+@$MARKET" | sort -u || true
    }
    CLAUDE_ERRORS=""
    # Run claude quietly and remember what it said when it failed. It must not
    # read our own input, which may be the rest of a list or of this script.
    ask_claude() {
        local out
        if out=$(claude "$@" < /dev/null 2>&1); then
            success "claude $*"
        else
            CLAUDE_ERRORS+="$out"$'\n'
        fi
    }

    if ! command -v claude &>/dev/null; then
        status=0
        grep -q "@$MARKET" "${HOME}/.claude/plugins/installed_plugins.json" 2>/dev/null || status=$?
        # 1 means that we read the file and found nothing.
        if [[ "$status" == 1 || ! -e "${HOME}/.claude/plugins/installed_plugins.json" ]]; then
            log "  You don't have Claude Code, so there are none."
        else
            fail "Our plugins stay: the claude command that removes them wasn't found"
            PROBLEMS=true
        fi
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would run claude plugin uninstall for each plugin from $MARKET${RESET}"
        [[ "$KEEP_MARKETPLACE" == true ]] || run claude plugin marketplace remove "$MARKET"
    elif ! PLUGINS=$(our_plugins); then
        fail "'claude plugin list' failed, so we can't tell which plugins you have"
        PROBLEMS=true
    else
        for plugin in $PLUGINS; do
            ask_claude plugin uninstall "$plugin"
        done
        [[ "$KEEP_MARKETPLACE" == true ]] || ask_claude plugin marketplace remove "$MARKET"

        # claude also fails for what was never there, so only its lists tell what is left.
        PLUGINS=$(our_plugins) || PLUGINS="unknown, because 'claude plugin list' failed"
        if [[ "$KEEP_MARKETPLACE" == true ]]; then
            log "  Our marketplace stays, as you asked."
        elif ! LISTED=$(claude plugin marketplace list < /dev/null 2>/dev/null); then
            PLUGINS+=" ('claude plugin marketplace list' failed)"
        elif [[ "$LISTED" == *"$MARKET"* ]]; then
            PLUGINS+=" the marketplace $MARKET"
        fi
        if [[ -n "$PLUGINS" ]]; then
            fail "Still in Claude Code:" $PLUGINS
            printf '%s' "$CLAUDE_ERRORS" | tail -n 8 | sed 's/^/      /'
            PROBLEMS=true
        else
            success "None of our plugins are left in Claude Code"
        fi
    fi
    log ""

    # Only say what is there. Whether to remove it is up to its owner.
    LINES=0
    # Print "path: what it is" and the command for it. Say nothing when the path isn't there.
    left() {
        local path="$1" what="$2" quoted
        [[ -e "$path" || -L "$path" ]] || return 0
        LINES=$((LINES + 1))
        shift 2
        printf '  %s\n' "$what: $path"
        if [[ $# -eq 0 ]]; then
            printf -v quoted '%q' "$path"
            if [[ -d "$path" && ! -L "$path" ]]; then set -- "rm -rf $quoted"; else set -- "rm $quoted"; fi
        fi
        printf '      %s\n' "$@"
    }
    log "${BOLD}What may be left${RESET}"
    log "  Nothing below was changed. Some of it may be yours or in use, so look before you remove it."
    log "  Go from top to bottom: the first commands need the folders that come later, and may remove some of the rest."
    log ""
    for folder in "$OWN/codex" "${HOME}/.codex"; do
        printf -v quoted '%q' "$folder"
        printf -v backups 'CLAVAIN_BACKUP_ROOT=%q' "$CODEX_DIR/.clavain-backups"
        left "$folder/clavain/scripts/install-codex-interverse.sh" \
            "Codex skills, prompts and settings. Look first: it deletes every prompt called clavain-*, and links in ~/.agents/skills that have the name of a skill of ours, wherever they lead" \
            "$backups bash $quoted/clavain/scripts/install-codex-interverse.sh uninstall --clone-root $quoted" \
            "$backups bash $quoted/clavain/scripts/install-codex.sh uninstall --source $quoted/clavain"
    done
    script="$OWN/sylveste/scripts/install-gemini-interverse.sh"
    printf -v quoted '%q' "$script"
    left "$script" "Gemini links" "bash $quoted uninstall"
    command=$(old_gemini_links command)
    if [[ -n "$command" ]]; then
        LINES=$((LINES + 1))
        printf '  %s\n      %s\n' "Gemini links into the folder of an older version, or into a copy that you downloaded there" "$command"
    fi
    for path in "${HOME}/.kimi-code/config.toml" "${HOME}/.kimi-code/AGENTS.md" "$CODEX_DIR/config.toml" "$CODEX_DIR/AGENTS.md"; do
        ! grep -q 'BEGIN CLAVAIN' "$path" 2>/dev/null ||
            left "$path" "Settings, in the parts between BEGIN CLAVAIN and END CLAVAIN" "Edit the file, if they are still there after the steps above"
    done
    ! grep -q '/clavain/' "$CODEX_DIR/hooks.json" 2>/dev/null ||
        left "$CODEX_DIR/hooks.json" "Settings, in the entries with /clavain/ in them" "Edit the file, if they are still there after the steps above"
    for path in ic clavain-cli zaka alwe; do
        left "$BIN/$path" "Program, or a link to one"
    done
    left "$OWN" "Our downloads and programs"
    for path in "${HOME}/.codex/clavain" "${HOME}/.codex"/inter* "${HOME}/.codex/tldr-swinton" "${HOME}/.codex/tool-time" \
        "${HOME}/.local/share/Sylveste" "${HOME}/.local/share/Demarch"; do
        left "$path" "Folder of an older version, if you didn't make it yourself"
    done
    for path in "${HOME}/.clavain/intercore.db"*; do
        left "$path" "Kernel database, with the runs of your projects"
    done
    left "$CODEX_DIR/.clavain-backups" "Files of yours that Clavain moved away when it was installed"
    [[ "$LINES" -gt 0 ]] || log "  We found nothing else."
    log ""

    if [[ "$DRY_RUN" == true ]]; then
        log "${BOLD}This was a preview. Nothing was changed.${RESET}"
    elif [[ "$PROBLEMS" == true ]]; then
        log "${RED}✗ Our plugins are not, or only partly, removed. See above.${RESET}"
        exit 1
    else
        log "${GREEN}✓ Our plugins are removed.${RESET}"
    fi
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

# claude CLI (optional, but the plugins need it)
if command -v claude &>/dev/null; then
    success "claude CLI found"
    HAS_CLAUDE=true
else
    warn "claude CLI not found"
    log "  Claude Code is required for Claude plugins. Install: ${BLUE}https://claude.ai/download${RESET}"
    HAS_CLAUDE=false
fi

if command -v jq &>/dev/null; then
    success "jq found"
else
    fail "jq not found"
    log "  jq is required. Install: ${BLUE}https://jqlang.github.io/jq/download/${RESET}"
    exit 1
fi

if command -v git &>/dev/null; then
    success "git found"
else
    fail "git not found"
    log "  git is required. Install: ${BLUE}https://git-scm.com/downloads${RESET}"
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

# bd / Beads CLI (OPTIONAL)
if command -v bd &>/dev/null; then
    success "bd (Beads CLI) found"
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

# Our own folder comes first: without it nothing is installed.
if [[ ! -f "$MARK" ]]; then
    if [[ -e "$OWN" || -L "$OWN" ]]; then
        fail "$OWN is already there, but this installer didn't make it. Move it away and run this again"
        exit 1
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would make the folder $OWN${RESET}"
    # Without -p, mkdir fails for a folder that somebody else has just made.
    elif ! { mkdir -p "${OWN%/*}" && mkdir "$OWN" && : > "$MARK"; }; then
        fail "Could not make the folder $OWN"
        exit 1
    fi
fi

# Download our repository $1 to folder $2 of our own folder, or update the copy there.
fetch() {
    local url="https://github.com/mistakeknot/$1.git" dir="$OWN/$2"
    if [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would download $url to $dir${RESET}"
    elif [[ ! -e "$dir" ]]; then
        log "  Downloading $url"
        try git clone "$url" "$dir"
    else
        log "  Updating $dir"
        try git -C "$dir" pull --ff-only && return 0
        log "      If this keeps failing, delete that folder and run this again."
        return 1
    fi
}

# Sets PLUGIN and PLUGIN_WHY. A failure here must not stop the kernel build.
install_claude_plugins() {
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
    PLUGIN_DIR=$(clavain_plugin)
    MODPACK="${PLUGIN_DIR}/scripts/modpack-install.sh"

    if [[ -n "$PLUGIN_DIR" ]] && [[ -f "$MODPACK" ]]; then
        log ""
        log "${BOLD}Installing Interverse companion plugins...${RESET}"
        if [[ "$DRY_RUN" == true ]]; then
            log "  ${DIM}[DRY RUN] Would run bash $MODPACK${RESET}"
            DISABLED=$(jq -r '[.plugins.hard_conflicts[]?.source] | join(" ")' "$PLUGIN_DIR/agent-rig.json" 2>/dev/null || true)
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
    elif [[ -n "$PLUGIN_DIR" ]]; then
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

# Make ~/.local/bin/$1 a link to our own program. Fails when that name is taken, because
# the file there may be somebody's own program.
TAKEN=""
name_it() {
    local link="$BIN/$1" program="$OWN/bin/$1"
    [[ "$(readlink "$link" 2>/dev/null)" != "$program" ]] || return 0
    if [[ -e "$link" || -L "$link" ]]; then
        TAKEN+=" $1"
        return 1
    fi
    mkdir -p "$BIN" && ln -s "$program" "$link"
}

# --- Kernel (ic) ---
log "${BOLD}Building the intercore kernel (ic)...${RESET}"
HAD_KERNEL=false
[[ ! -x "$OWN/bin/ic" ]] || HAD_KERNEL=true
if ! fetch intercore intercore; then
    KERNEL_WHY="its source could not be downloaded"
elif [[ "$DRY_RUN" == true ]]; then
    run go build -C "$OWN/intercore" -mod=readonly -o "$OWN/bin/ic" ./cmd/ic
    log "  ${DIM}[DRY RUN] Would link ~/.local/bin/ic to it, if nothing else has that name${RESET}"
elif ! try go build -C "$OWN/intercore" -mod=readonly -o "$OWN/bin/ic" ./cmd/ic; then
    KERNEL_WHY="the build failed"
elif ! (cd "$HOME" && "$OWN/bin/ic" version) >/dev/null 2>&1; then
    KERNEL_WHY="it was built but does not run"
elif ! name_it ic; then
    KERNEL_WHY="it was built, but ~/.local/bin/ic could not be made"
    [[ -z "$TAKEN" ]] || KERNEL_WHY="it was built, but ~/.local/bin/ic is another file, or an older version"
else
    KERNEL=installed
    # Projects inside the home folder can share this database. Others need their own, which
    # the next steps say. Never make one in the current directory: that is somebody's project.
    if ! (cd "$HOME" && try "$OWN/bin/ic" init && "$OWN/bin/ic" health >/dev/null 2>&1); then
        KERNEL_WHY="its health check failed: run 'ic health' to see why"
    fi
fi
[[ "$DRY_RUN" == true || "$KERNEL" == failed ]] || success "ic was built and runs"
[[ -z "$KERNEL_WHY" ]] || warn "Kernel: $KERNEL_WHY"
log ""

# --- Codex CLI (optional) ---
if command -v codex &>/dev/null; then
    log "${BOLD}Codex CLI detected: Codex skills${RESET}"
    # Clavain's own installer for Codex. It downloads the companions to our folder too. What
    # it moves away in Codex's settings must not end up in there, but with those settings.
    codex_installer() {
        (cd "$OWN/codex/clavain" && CLAVAIN_BACKUP_ROOT="$CODEX_DIR/.clavain-backups" \
            CLAVAIN_CLI_LINK="$OWN/bin/clavain-cli" \
            bash scripts/install-codex-interverse.sh "$@" --source "$OWN/codex/clavain" --clone-root "$OWN/codex")
    }
    if ! fetch Clavain codex/clavain; then
        CODEX=failed CODEX_WHY="their installer could not be downloaded"
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would run its scripts/install-codex-interverse.sh${RESET}"
    elif ! { mkdir -p "$OWN/bin" && codex_installer install 2>&1; }; then
        CODEX=failed CODEX_WHY="their installer failed"
    elif ! name_it clavain-cli; then
        CODEX=failed CODEX_WHY="the link ~/.local/bin/clavain-cli could not be made"
        [[ "$TAKEN" != *clavain-cli ]] || CODEX_WHY="your ~/.local/bin/clavain-cli is another file, or an older version"
    elif REPORT=$(codex_installer doctor --json 2>/dev/null); then
        CODEX=installed
    elif jq -e '.interverse_companions.status == "ok" and (.clavain.issues | length > 0 and all(contains("tldrs")))' \
        <<< "$REPORT" &>/dev/null; then
        # A tool of its own that hardly any newcomer has. Clavain works without it.
        CODEX=installed CODEX_WHY="without the optional program tldrs, so Clavain adds no code summaries to your prompts"
    else
        CODEX=failed CODEX_WHY="they were installed, but their check found problems"
        jq -er '.clavain.issues[] | "      " + .' <<< "$REPORT" 2>/dev/null || true
    fi
    [[ -z "$CODEX_WHY" ]] || warn "Codex skills: $CODEX_WHY"
    log ""
else
    debug "Codex CLI not found, skipping Codex skill setup"
fi

# --- Gemini CLI (optional) ---
if command -v gemini &>/dev/null; then
    log "${BOLD}Gemini CLI detected: Gemini skills${RESET}"
    if ! fetch Sylveste sylveste; then
        GEMINI=failed GEMINI_WHY="their installer could not be downloaded"
    elif [[ "$DRY_RUN" == true ]]; then
        log "  ${DIM}[DRY RUN] Would run its scripts/install-gemini-interverse.sh${RESET}"
    elif GEMINI_OUT=$(bash "$OWN/sylveste/scripts/install-gemini-interverse.sh" install 2>&1); then
        GEMINI=installed
        if [[ "$GEMINI_OUT" == *"Kept "* ]]; then
            GEMINI_WHY="without those whose name is already in use"
            KEPT=$(printf '%s\n' "$GEMINI_OUT" | grep '^Kept ')
            OLD_LINKS=$(old_gemini_links command)
            if [[ -n "$OLD_LINKS" ]]; then
                # One command for all of these, under the next steps, instead of a line for each.
                KEPT=$(printf '%s\n' "$KEPT" | grep -vF "$(old_gemini_links | sed 's/^/Kept /; s/$/, so/')" || true)
            fi
            [[ -z "$KEPT" ]] || printf '%s\n' "$KEPT" | sed 's/^/      /'
        fi
    else
        GEMINI=failed GEMINI_WHY="their installer failed"
        printf '%s\n' "$GEMINI_OUT" | tail -n 8 | sed 's/^/      /'
    fi
    [[ -z "$GEMINI_WHY" ]] || warn "Gemini skills: $GEMINI_WHY"
    log ""
else
    debug "Gemini CLI not found, skipping Gemini skill setup"
fi

# --- Result ---
if [[ "$DRY_RUN" == true ]]; then
    log "${BOLD}This was a preview. Nothing was changed.${RESET}"
    log ""
    exit 0
fi

# An earlier kernel may still be there after a failed download or build.
if [[ "$KERNEL" == failed && "$HAD_KERNEL" == true && "$(readlink "$BIN/ic" 2>/dev/null)" == "$OWN/bin/ic" ]] &&
    (cd "$HOME" && "$OWN/bin/ic" version) >/dev/null 2>&1; then
    KERNEL_WHY="$KERNEL_WHY; the copy from an earlier install still runs"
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
log ""

STATUS=0
if [[ " $KERNEL $PLUGIN $COMPANIONS $CODEX $GEMINI " == *" failed "* ]]; then
    STATUS=1
fi
if [[ "$STATUS" == 0 && "$PLUGIN" == skipped ]]; then
    log "${YELLOW}Installed without the Clavain plugin, which needs Claude Code.${RESET}"
elif [[ "$STATUS" == 0 && ( -n "$COMPANIONS_WHY" || "$PLUGIN_OFF" == true ) ]]; then
    log "${GREEN}✓ Sylveste is installed,${RESET} except for the parts marked above."
elif [[ "$STATUS" == 0 ]]; then
    log "${GREEN}✓ Sylveste is installed.${RESET}"
elif [[ " $KERNEL $PLUGIN $CODEX $GEMINI " == *" installed "* || "$PLUGIN" == present ]]; then
    log "${RED}✗ Sylveste is only partly installed.${RESET}"
else
    log "${RED}✗ Sylveste was not installed.${RESET}"
fi

# --- Next steps ---
log ""
log "${BOLD}Next steps:${RESET}"
for name in $TAKEN; do
    log "  - You already have a program called ${name}. To use ours instead, keep the other one under"
    log "    a new name, and then run this installer again:"
    printf '      mv -i %q %q\n' "$BIN/$name" "$BIN/$name.old"
done
if [[ "$KERNEL" == failed && "$TAKEN" != *" ic"* ]]; then
    log "  - Kernel: fix the error shown above, then run this installer again."
elif [[ ":$PATH:" != *":${HOME}/.local/bin:"* ]]; then
    log "  - Put ~/.local/bin on your PATH:  ${BLUE}export PATH=\"\$HOME/.local/bin:\$PATH\"${RESET}"
fi
case "$PLUGIN" in
    skipped) log "  - Clavain: install Claude Code (${BLUE}https://claude.ai/download${RESET}), then run this installer again." ;;
    failed)  log "  - Clavain: fix the error shown above, then run this installer again." ;;
    *)
        [[ "$PLUGIN_OFF" == false ]] ||
            log "  - Turn Clavain on:                  ${BLUE}claude plugin enable clavain@$MARKET${RESET}"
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
case "$CODEX" in
    installed) log "  - Codex: restart it to load the skills.  ${BLUE}${GUIDES}/guide-codex-setup.md${RESET}" ;;
    failed)    log "  - Codex: see ${BLUE}${GUIDES}/guide-codex-setup.md${RESET}" ;;
esac
if [[ -n "$OLD_LINKS" ]]; then
    log "  - Gemini still uses links into the folder of an older version, or into a copy that you"
    log "    downloaded there. To use ours, remove those links and then run this installer again:"
    printf '      %s\n' "$OLD_LINKS"
fi
[[ "$GEMINI" == skipped ]] || log "  - Gemini: see ${BLUE}${GUIDES}/guide-gemini-setup.md${RESET}"
! command -v kimi &>/dev/null || log "  - Kimi isn't set up by this installer: see ${BLUE}${GUIDES}/guide-kimi-host.md${RESET}"
log "  - Guide: ${BLUE}${GUIDES}/guide-full-setup.md${RESET}"
log ""
exit "$STATUS"

}
