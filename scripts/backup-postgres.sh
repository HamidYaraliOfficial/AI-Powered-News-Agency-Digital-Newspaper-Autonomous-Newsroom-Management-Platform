#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Create and validate a custom-format PostgreSQL backup from the Compose DB service.
# Backups are sensitive plaintext database exports; store them on encrypted storage.

ROOT_DIR="$(cd "$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="\${BACKUP_DIR:-\${ROOT_DIR}/backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="\${BACKUP_DIR}/newsroom-\${TIMESTAMP}.dump"
PARTIAL_FILE="\${BACKUP_FILE}.partial"

mkdir -p "\${BACKUP_DIR}"
chmod 700 "\${BACKUP_DIR}"
trap 'rm -f "\${PARTIAL_FILE}"' EXIT

docker compose -f "\${ROOT_DIR}/docker-compose.yml" exec -T db sh -lc \
  'pg_dump --no-owner --no-acl --format=custom --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' \
  > "\${PARTIAL_FILE}"

test -s "\${PARTIAL_FILE}"
docker compose -f "\${ROOT_DIR}/docker-compose.yml" exec -T db pg_restore --list - \
  < "\${PARTIAL_FILE}" > /dev/null

mv "\${PARTIAL_FILE}" "\${BACKUP_FILE}"
chmod 600 "\${BACKUP_FILE}"
trap - EXIT

printf 'Backup created and structurally validated: %s\n' "\${BACKUP_FILE}"
printf 'Record the SHA-256 digest in the backup inventory:\n'
sha256sum "\${BACKUP_FILE}"
