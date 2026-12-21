#!/bin/bash
# Encrypted backups of the database. The same script works for MySQL and PostgreSQL.
#
#   backup.sh schedule            every day at BACKUP_HOUR (this is what the container runs)
#   backup.sh now                 a backup at once
#   backup.sh list                the backups that exist
#   backup.sh check FILE          reads the whole file without restoring it
#   backup.sh restore FILE yes    replaces the WHOLE database with the backup
#   backup.sh healthy             is there a backup from the last 26 hours
set -euo pipefail
umask 077

: "${BACKUP_PASSWORD:?set BACKUP_PASSWORD in deploy/.env}"
export BACKUP_PASSWORD

if [ "$DB_ENGINE" = mysql ]; then
    export MYSQL_PWD="$DB_PASSWORD"
    dump() {
        mysqldump -h db -u "$DB_USER" --single-transaction --no-tablespaces --set-gtid-purged=OFF \
            --default-character-set=utf8mb4 "$DB_NAME"
    }
    empty() {
        mysql -h db -u "$DB_USER" -e "DROP DATABASE \`$DB_NAME\`; CREATE DATABASE \`$DB_NAME\` \
            CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    }
    load() { mysql -h db -u "$DB_USER" --default-character-set=utf8mb4 "$DB_NAME"; }
else
    export PGPASSWORD="$DB_PASSWORD" PGOPTIONS="-c client_min_messages=warning"
    run_psql() { psql -h db -U "$DB_USER" -d "$DB_NAME" -q -v ON_ERROR_STOP=1 "$@"; }
    dump() { pg_dump -h db -U "$DB_USER" --no-owner --no-privileges "$DB_NAME"; }
    empty() { run_psql -c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"; }
    load() { run_psql -o /dev/null; }
fi

encrypt() { openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:BACKUP_PASSWORD; }
decrypt() { openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSWORD; }

# The steps are joined with "&&": "set -e" does not work in a function called from "if".
now() {
    local file
    file="/backups/${1:-hotel}-$(date +%Y-%m-%d-%H%M%S).sql.gz.enc"
    # Written under another name first, so that an interrupted backup never looks like a good one.
    dump | gzip | encrypt > "$file.part" &&
        check "$file.part" &&
        mv "$file.part" "$file" &&
        echo "Backup made: $(basename "$file") ($(du -h "$file" | cut -f1))"
}

# The last lines of a complete dump say so, in both databases.
check() {
    decrypt < "$1" | gunzip | tail -n 8 | grep -q "ump complete" ||
        { echo "The file is damaged or incomplete, or BACKUP_PASSWORD is another one: $1" >&2; return 1; }
}

clean_old() {
    find /backups -maxdepth 1 -name '*.sql.gz.enc.part' -delete
    find /backups -maxdepth 1 -name '*.sql.gz.enc' -mtime "+$BACKUP_KEEP_DAYS" -delete
}

restore() {
    local file
    file="/backups/$(basename "${1:?which file? see: backup.sh list}")"
    check "$file"
    if [ "${2:-}" != yes ]; then
        echo "The file is good. This would replace the WHOLE database $DB_NAME."
        echo "Stop the application first, then repeat the command with: yes"
        return 1
    fi
    now before-restore
    empty
    decrypt < "$file" | gunzip | load
    echo "Restored from $(basename "$file")"
}

pause() {
    sleep "$1" &
    wait $! # so that the container stops at once
}

schedule() {
    # A new server, or one that was switched off at that hour, does not wait for the night.
    healthy || attempt
    while true; do
        next=$(date -d "today $BACKUP_HOUR:00" +%s)
        [ "$next" -gt "$(date +%s)" ] || next=$(date -d "tomorrow $BACKUP_HOUR:00" +%s)
        pause $((next - $(date +%s)))
        attempt
    done
}

# Old backups are deleted only after a new one was made.
attempt() {
    until now; do
        echo "BACKUP FAILED, the next attempt is in 10 minutes" >&2
        pause 600
    done
    clean_old
}

healthy() {
    [ -n "$(find /backups -maxdepth 1 -name 'hotel-*.sql.gz.enc' -mmin -1560 -print -quit)" ]
}

case "${1:-}" in
    schedule)
        trap 'exit 0' TERM INT
        schedule
        ;;
    now) now ;;
    list) ls -lh /backups ;;
    check) check "/backups/$(basename "${2:?which file?}")" && echo "The file is good." ;;
    restore) restore "${2:-}" "${3:-}" ;;
    healthy) healthy ;;
    *)
        grep '^#   ' "$0"
        exit 1
        ;;
esac
