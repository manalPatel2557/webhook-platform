#!/bin/sh
# Inside the backup image, for infra/backup/restore-test.sh (DR-11): retention keeps seven, then
# a fresh backup with a throwaway age key is decrypted and restored into database $RESTORE_DB.
set -eu -o pipefail
: "${RESTORE_DB:?}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/local" "$work/offsite"
: >"$work/offsite/.offsite"
age-keygen -o "$work/identity" 2>/dev/null
for i in 1 2 3 4 5 6 7 8; do  # eight older backups: after one more run, seven must be left
  : >"$work/local/webhooks-20000101T00000${i}Z.dump.age"
  : >"$work/offsite/webhooks-20000101T00000${i}Z.dump.age"
done

BACKUP_AGE_RECIPIENT=$(age-keygen -y "$work/identity") BACKUP_OFFSITE_DIR=self-test \
  BACKUP_LOCAL="$work/local" BACKUP_OFFSITE="$work/offsite" sh /backup/backup.sh

for dir in "$work/local" "$work/offsite"; do
  n=$(ls -1 "$dir"/*.dump.age | wc -l)
  [ "$n" -eq 7 ] || { echo "FAIL retention: $n dumps in $dir, expected 7" >&2; exit 1; }
  [ ! -e "$dir/webhooks-20000101T000002Z.dump.age" ] || { echo "FAIL retention kept an old file" >&2; exit 1; }
done
newest=$(ls -1 "$work/offsite"/webhooks-*.dump.age | sort -r | head -n 1)
newest_chain=$(ls -1 "$work/offsite"/webhooks-*.audit-chain.tsv | sort -r | head -n 1)
[ -e "$newest_chain" ] || { echo "FAIL missing DR-13 audit-chain.tsv" >&2; exit 1; }
cmp -s "$newest_chain" "$work/local/$(basename "$newest_chain")" || { echo "FAIL off-site chain TSV differs" >&2; exit 1; }
cmp -s "$newest" "$work/local/$(basename "$newest")" || { echo "FAIL off-site copy differs" >&2; exit 1; }
if pg_restore --list "$newest" >/dev/null 2>&1; then echo "FAIL backup is not encrypted" >&2; exit 1; fi
echo "PASS retention keeps 7; off-site copy identical; file is encrypted"

BACKUP_AGE_IDENTITY_FILE="$work/identity" sh /backup/restore.sh "$newest" "$RESTORE_DB"
