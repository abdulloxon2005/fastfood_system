#!/bin/sh
# Bazani xavfsiz nusxalaydi (cron: 0 3 * * * /srv/fastfood/deploy/backup.sh)
set -e
cd /srv/fastfood
# cron .env ni o'qimaydi — DJANGO_DB_PATH va boshqalar shu yerdan olinadi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
mkdir -p backups
DB="${DJANGO_DB_PATH:-db.sqlite3}"
sqlite3 "$DB" ".backup 'backups/db-$(date +%F).sqlite3'"
tar czf "backups/media-$(date +%F).tar.gz" media 2>/dev/null || true
find backups -type f -mtime +14 -delete
