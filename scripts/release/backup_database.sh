#!/usr/bin/env bash
# Copies the whole database into one locked file, after proving that the copy can be restored.
# Needs DATABASE_URL, BACKUP_PASSWORD and an empty test database in REHEARSAL_URL. Usage: backup_database.sh <folder>
set -euo pipefail
: "${DATABASE_URL:?}" "${BACKUP_PASSWORD:?Add the BACKUP_PASSWORD secret}" "${REHEARSAL_URL:?}"
out="${1:?Give a folder}"; mkdir -p "$out"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
plain="$work/database.dump"

# The Python side writes postgresql+psycopg://, and a pooled address can't be copied from
address="$(printf %s "$DATABASE_URL" | sed -E 's#^postgres(ql)?(\+[a-z0-9]+)?:#postgresql:#; s#-pooler\.#.#')"
export PGCONNECT_TIMEOUT=30
pg_dump --dbname="$address" --format=custom --schema=public --no-owner --no-privileges --file="$plain"

rows() { psql "$1" -X -A -t -F ' ' -c "select 'rates', count(*) from bullion_rate_observations union all select 'news', count(*) from news_articles union all select 'forecasts', count(*) from forecast_runs order by 1"; }
pg_restore --dbname="$REHEARSAL_URL" --clean --if-exists --no-owner --no-privileges --exit-on-error "$plain"
echo "Rows in the copy, after restoring it into a test database:"; rows "$REHEARSAL_URL" | tee "$work/copy"
[ "$(awk '$1=="rates"{print $2}' "$work/copy")" -ge "${LEAST_RATES:-2000}" ] || { echo "Too few rates in the copy. Not kept."; exit 1; }

file="$out/vmd-database-$(date -u +%Y-%m-%d-%H%M).dump.gpg"
gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 --s2k-digest-algo SHA512 --s2k-count 65011712 --output "$file" "$plain" 3<<<"$BACKUP_PASSWORD"
echo "Kept: $(basename "$file"), $(du -h "$file" | cut -f1)"
