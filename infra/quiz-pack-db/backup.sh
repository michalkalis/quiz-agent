#!/usr/bin/env bash
# Encrypted logical backup of the production database (#193 — beta hardening, task 193.4).
#
# Dump AND encryption both run on the production server (its forced command
# infra/hetzner/backup-ssh.sh pipes pg_dump straight into `openssl cms -encrypt`),
# so only ciphertext ever crosses the wire. Encryption is to a public X.509
# certificate (the private key is kept offline by the founder), so the machine
# running this script can write backups but never read them.
#
# Called every night from main by backup.yml in the private backups repo, which
# is why this directory keeps its old name.
#
# Usage: DB_SSH_HOST=<ssh alias> infra/quiz-pack-db/backup.sh <out.cms>
# DB_SSH_HOST's key must be locked to backup-ssh.sh. Restore: docs/setup/db-backup.md.
set -euo pipefail

out="${1:?usage: backup.sh <output-file>}"
host="${DB_SSH_HOST:?DB_SSH_HOST (ssh alias of the production server) is required}"

if ! ssh "$host" dump > "$out"; then
  echo "dump/encrypt failed on ${host}" >&2
  rm -f "$out"
  exit 1
fi

# From here on, "file exists" means "valid encrypted backup": every check
# that rejects the output also deletes it, so the caller can upload blindly.
# Fail loud on anything that is not ciphertext: a custom-format dump starts
# with the PGDMP magic, and its table of contents names our tables in clear.
size=$(wc -c < "$out" | tr -d ' ')
if [[ "$size" -lt 100000 ]]; then
  echo "backup suspiciously small (${size} bytes)" >&2
  rm -f "$out"
  exit 1
fi
if head -c 5 "$out" | grep -q PGDMP || grep -aq generation_orders "$out"; then
  echo "output is NOT encrypted, refusing to keep it" >&2
  rm -f "$out"
  exit 1
fi
echo "encrypted backup written: ${out} (${size} bytes)"

# Fail the nightly run before the server disk fills up, so the failure email
# doubles as the disk alarm; the backup above is already valid and gets uploaded
# regardless.
used=$(ssh "$host" df | tr -dc '0-9')
echo "server disk used: ${used}%"
if [[ -z "$used" || "$used" -ge "${DISK_ALERT_PERCENT:-80}" ]]; then
  echo "server disk at ${used:-unknown}% — free space (docs/setup/db-backup.md)" >&2
  exit 2
fi
