#!/usr/bin/env bash
# Puts a locked backup into a database. Restore into a NEW, empty Neon branch first, look at it, and only then switch the site over.
# Needs TARGET_DATABASE_URL. It asks for the backup password. Usage: restore_database.sh <file.dump.gpg>
set -euo pipefail
file="${1:?Give the backup file}"; : "${TARGET_DATABASE_URL:?Set TARGET_DATABASE_URL to the database to fill}"
target="$(printf %s "$TARGET_DATABASE_URL" | sed -E 's#^postgres(ql)?(\+[a-z0-9]+)?:#postgresql:#; s#-pooler\.#.#')"
host="$(printf %s "$target" | sed -E 's#^[^@]*@##; s#[/?].*$##')"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT

if [ -z "${BACKUP_PASSWORD:-}" ]; then read -r -s -p "Backup password: " BACKUP_PASSWORD; echo; fi
gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt --output "$work/database.dump" "$file" 3<<<"$BACKUP_PASSWORD"

there="$(psql "$target" -X -A -t -c "select coalesce(sum(n_live_tup), 0) from pg_stat_user_tables")"
echo "This will REPLACE every table in: $host"
echo "It has about $there rows now."
if [ "${YES:-}" != "$host" ]; then
  read -r -p "Type the address above to go on: " answer
  [ "$answer" = "$host" ] || { echo "Nothing was changed."; exit 1; }
fi
# All or nothing: if anything fails, the database stays as it was
pg_restore --dbname="$target" --clean --if-exists --no-owner --no-privileges --single-transaction --exit-on-error "$work/database.dump"
psql "$target" -X -c "select count(*) as rates, max(observed_at) as newest from bullion_rate_observations"
