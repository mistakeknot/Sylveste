#!/usr/bin/env bash
# Regenerate the interchart HTML and publish it through gsvdotcom at /interchart/.
# Uses a git worktree for the gsvdotcom repo so it never disturbs the main working tree.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INTERCHART_DIR="$SCRIPT_DIR"
DEFAULT_ROOT="$(git -C "$INTERCHART_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$INTERCHART_DIR/../.." && pwd))"

VALIDATE_ONLY=0
if [ "${1:-}" = "--validate-destination" ]; then
  VALIDATE_ONLY=1
  shift
fi

SYLVESTE_ROOT="${1:-$DEFAULT_ROOT}"
GSVDOTCOM_ROOT="${2:-${GSVDOTCOM_ROOT:-$HOME/projects/gsvdotcom}}"
TARGET_REL="public/interchart/embed/index.html"
TARGET_REMOTE="${INTERCHART_DEPLOY_REMOTE:-origin}"
TARGET_BRANCH="${INTERCHART_DEPLOY_BRANCH:-main}"
TARGET_REF="refs/heads/${TARGET_BRANCH}"
LIVE_URL="https://generalsystemsventures.com/interchart/"
LOCK_FILE="${TMPDIR:-/tmp}/interchart-publish-${UID:-unknown}.lock"
SCAN_CACHE="${INTERCHART_SCAN_CACHE:-$INTERCHART_DIR/data/scan.json}"

# Canonical GitHub identities for the active gensysven site repository
# (gensysven/gsvdotcom and its documented alias gensysven/generalsystemsventures).
# Archived mistakeknot/gsvdotcom is explicitly rejected. Exact anchored match only.
canonical_gsvdotcom_identity() {
  local url="$1"
  if [[ "$url" =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)(gensysven/(gsvdotcom|generalsystemsventures))(\.git)?$ ]]; then
    printf '%s\n' "${BASH_REMATCH[2]}"
    return 0
  fi
  return 1
}

validate_deploy_destination() {
  local repo_root="$1"
  local remote_name="$2"
  local branch_name="$3"

  if [ "$remote_name" != "origin" ]; then
    echo "interchart: refusing deploy to unapproved remote '${remote_name:-<empty>}' (expected 'origin')" >&2
    return 1
  fi

  if [ "$branch_name" != "main" ]; then
    echo "interchart: refusing deploy to unapproved branch '${branch_name:-<empty>}' (expected 'main')" >&2
    return 1
  fi

  if ! git -C "$repo_root" rev-parse --show-toplevel >/dev/null 2>&1; then
    echo "interchart: gsvdotcom checkout not found at $repo_root" >&2
    return 1
  fi

  local fetch_urls push_urls url identity canonical_identity=""
  fetch_urls="$(git -C "$repo_root" remote get-url --all "$remote_name" 2>/dev/null || true)"
  if [ -z "$fetch_urls" ]; then
    echo "interchart: expected canonical gsvdotcom origin, found '<missing>'" >&2
    return 1
  fi
  while IFS= read -r url; do
    if ! identity="$(canonical_gsvdotcom_identity "$url")"; then
      echo "interchart: refusing unapproved gsvdotcom origin fetch URL '$url'" >&2
      return 1
    fi
    if [ -z "$canonical_identity" ]; then
      canonical_identity="$identity"
    elif [ "$identity" != "$canonical_identity" ]; then
      echo "interchart: refusing mixed gsvdotcom origin fetch URLs ('$canonical_identity' vs '$identity' from '$url')" >&2
      return 1
    fi
  done <<< "$fetch_urls"

  push_urls="$(git -C "$repo_root" remote get-url --push --all "$remote_name" 2>/dev/null || true)"
  if [ -z "$push_urls" ]; then
    echo "interchart: expected canonical gsvdotcom push URL, found '<missing>'" >&2
    return 1
  fi
  while IFS= read -r url; do
    if ! identity="$(canonical_gsvdotcom_identity "$url")"; then
      echo "interchart: refusing unapproved gsvdotcom origin push URL '$url'" >&2
      return 1
    fi
    if [ "$identity" != "$canonical_identity" ]; then
      echo "interchart: refusing mixed gsvdotcom origin fetch/push URLs ('$canonical_identity' vs '$identity' from '$url')" >&2
      return 1
    fi
  done <<< "$push_urls"
}

if [ ! -d "$SYLVESTE_ROOT/interverse" ] || [ ! -d "$SYLVESTE_ROOT/os" ]; then
  echo "interchart: Sylveste root not found at $SYLVESTE_ROOT" >&2
  exit 1
fi

validate_deploy_destination "$GSVDOTCOM_ROOT" "$TARGET_REMOTE" "$TARGET_BRANCH"

if [ "$VALIDATE_ONLY" = "1" ]; then
  echo "interchart: destination validated ($TARGET_REMOTE/$TARGET_BRANCH)"
  exit 0
fi

if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK_FILE"
  if ! flock -n 9; then
    echo "interchart: publish already in progress ($LOCK_FILE)"
    exit 0
  fi
fi

echo "interchart: source=$SYLVESTE_ROOT target=$GSVDOTCOM_ROOT/$TARGET_REL"

canonical_publish_hash() {
  node -e "const fs=require('fs'); const crypto=require('crypto'); let text=fs.readFileSync(process.argv[1], 'utf8'); text=text.replace(/(\"generated\"\s*:\s*\")[^\"]+(\")/, '\$1__CANONICALIZED__\$2'); process.stdout.write(crypto.createHash('sha256').update(text).digest('hex'));" "$1"
}

TMP_WORK=$(mktemp -d)
TMPHTML="$TMP_WORK/ecosystem.html"
WORKTREE_DIR="$TMP_WORK/worktree"
cleanup() {
  if [ -n "${WORKTREE_DIR:-}" ]; then
    git -C "$GSVDOTCOM_ROOT" worktree remove --force "$WORKTREE_DIR" 2>/dev/null || true
  fi
  if [ -n "${TMP_WORK:-}" ]; then
    rm -rf "$TMP_WORK"
  fi
}
trap cleanup EXIT

# Materialize the published diagram from gsvdotcom origin/main BEFORE generation
# so Guard 2 strictly checks the new scan against the live publication baseline.
git -C "$GSVDOTCOM_ROOT" fetch --quiet "$TARGET_REMOTE" "$TARGET_BRANCH"
if ! git -C "$GSVDOTCOM_ROOT" rev-parse --verify --quiet "refs/remotes/$TARGET_REMOTE/$TARGET_BRANCH" >/dev/null; then
  echo "interchart: remote ref refs/remotes/$TARGET_REMOTE/$TARGET_BRANCH not found after fetch" >&2
  exit 1
fi
git -C "$GSVDOTCOM_ROOT" worktree add --quiet --detach "$WORKTREE_DIR" "refs/remotes/$TARGET_REMOTE/$TARGET_BRANCH"

BASELINE_HTML="$WORKTREE_DIR/$TARGET_REL"
if [ ! -f "$BASELINE_HTML" ] || [ ! -r "$BASELINE_HTML" ]; then
  echo "interchart: REFUSING TO WRITE — published baseline missing or unreadable at $TARGET_REL in $TARGET_REMOTE/$TARGET_BRANCH" >&2
  exit 3
fi
cp -f "$BASELINE_HTML" "$TMPHTML"

# Generate into the temp file while refreshing the checked-in scan cache only
# after all guards (including Guard 2 against BASELINE_HTML) pass.
INTERCHART_SCAN_CACHE="$SCAN_CACHE" \
  INTERCHART_BASELINE_HTML="$BASELINE_HTML" \
  bash "$SCRIPT_DIR/generate.sh" "$SYLVESTE_ROOT" "$TMPHTML"

NODE_COUNT=$(node -e "const fs=require('fs'); const j=JSON.parse(fs.readFileSync(process.argv[1], 'utf8')); console.log(j.stats.nodes);" "$SCAN_CACHE")
EDGE_COUNT=$(node -e "const fs=require('fs'); const j=JSON.parse(fs.readFileSync(process.argv[1], 'utf8')); console.log(j.stats.edges);" "$SCAN_CACHE")

# No-op if the published target is unchanged relative to origin/main.
if [ -f "$WORKTREE_DIR/$TARGET_REL" ]; then
  OLD_HASH=$(canonical_publish_hash "$WORKTREE_DIR/$TARGET_REL")
  NEW_HASH=$(canonical_publish_hash "$TMPHTML")
  if [ "$OLD_HASH" = "$NEW_HASH" ]; then
    echo "interchart: no changes for $LIVE_URL"
    exit 0
  fi
fi

# Re-validate destination remote, branch, and canonical push URLs before staging/pushing.
validate_deploy_destination "$WORKTREE_DIR" "$TARGET_REMOTE" "$TARGET_BRANCH"

mkdir -p "$(dirname "$WORKTREE_DIR/$TARGET_REL")"
cp -f "$TMPHTML" "$WORKTREE_DIR/$TARGET_REL"
git -C "$WORKTREE_DIR" add "$TARGET_REL"
if git -C "$WORKTREE_DIR" diff --cached --quiet; then
  echo "interchart: no changes to publish"
  exit 0
fi
git -C "$WORKTREE_DIR" commit -m "chore: regenerate interchart ($NODE_COUNT nodes, $EDGE_COUNT edges)"
git -C "$WORKTREE_DIR" push "$TARGET_REMOTE" "HEAD:$TARGET_REF"

echo "interchart: published to $LIVE_URL ($NODE_COUNT nodes, $EDGE_COUNT edges)"
