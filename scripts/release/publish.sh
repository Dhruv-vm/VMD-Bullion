#!/usr/bin/env bash
# Tests, builds and publishes the website, then opens it to see that it works. If it doesn't, the version before is put back.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here/../../frontend"

version="$(node -p 'require("./package.json").version')"
commit="$(git rev-parse --short HEAD 2>/dev/null || echo local)"
config=dist/server/wrangler.json

echo "== Checking version $version"
rm -rf .next # left by a local preview, and its old types would fail the check
npm run lint
npx tsc --noEmit
npm test
npm run build:cloudflare

before="$(npx wrangler deployments list --config "$config" --json | node "$here/live_version.mjs")"
echo "== Live before this: $before"

echo "== Publishing version $version"
npx wrangler deploy --config "$config" --tag "v$version" --message "v$version ($commit)"

echo "== Opening the site"
if node "$here/health_check.mjs" "$version"; then
  echo "== Version $version is live."
else
  echo "== The new version is not healthy. Going back to $before"
  npx wrangler rollback "$before" --config "$config" --message "Back from v$version, which failed its check"
  node "$here/health_check.mjs"
  echo "== The version before is live again. Version $version was NOT published."
  exit 1
fi
