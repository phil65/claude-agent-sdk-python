#!/usr/bin/env bash
# List upstream (anthropics/claude-agent-sdk-python) commits that touch src/ since the
# last reviewed one (the `pin` of its watcher in .repodeck.toml), oldest first.
# CLI-version bumps and release commits are left out.
#
# Usage: scripts/upstream_since.sh [<sha>]   (default: the sha recorded in .repodeck.toml)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if ! git remote get-url upstream >/dev/null 2>&1; then
  echo "No 'upstream' remote. Add it (fetch only):" >&2
  echo "  git remote add upstream https://github.com/anthropics/claude-agent-sdk-python.git" >&2
  echo "  git remote set-url --push upstream no_push" >&2
  exit 1
fi
since=${1:-$(awk '/^\[\[/ { ours = 0 } /^repo = "anthropics\/claude-agent-sdk-python"/ { ours = 1 }
  ours && /^pin = "/ { split($0, part, "\""); print part[2]; exit }' .repodeck.toml)}
if [[ -z $since ]]; then
  echo "No pin of anthropics/claude-agent-sdk-python found in .repodeck.toml; pass a sha." >&2
  exit 1
fi
git fetch -q upstream main
git log --no-merges --reverse --format='%h %cs %s' "$since"..upstream/main -- src |
  command grep -vE 'bump bundled CLI|chore: release' || true
echo "--- since $since; upstream/main is $(git log -1 --format='%h (%cs)' upstream/main)"
