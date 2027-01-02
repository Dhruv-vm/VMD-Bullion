#!/usr/bin/env bash
# Puts an earlier version of the website back. Usage: go_back.sh [version id]. Without an id: the one before the live one.
# Rates, news and the database are not touched. Set YES=1 to skip the question.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here/../../frontend"
name=vmd-bullion

list="$(npx wrangler deployments list --name "$name" --json | node "$here/live_version.mjs" list)"
echo "$list" | cut -f2-
target="${1:-$(echo "$list" | sed -n 2p | cut -f1)}"
[ -n "$target" ] || { echo "There is no earlier version."; exit 1; }
[[ "$target" =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || { echo "That is not a version id: $target"; exit 1; }

echo; echo "Going back to: $(echo "$list" | grep "^$target" | cut -f2- || true) ($target)"
if [ "${YES:-}" != 1 ]; then
  read -r -p "Type yes to go on: " answer
  [ "$answer" = yes ] || { echo "Nothing was changed."; exit 1; }
fi
npx wrangler rollback "$target" --name "$name" --message "Put back by hand"
node "$here/health_check.mjs"
