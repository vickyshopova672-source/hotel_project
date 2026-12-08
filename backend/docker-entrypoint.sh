#!/bin/sh
# Container start-up: wait for the database, apply migrations, create the
# superadmin on the very first start (if configured), then run the server.
set -eu

echo "Waiting for the database..."
python - <<'PY'
import sys, time
import django
django.setup()
from django.db import connection
for attempt in range(60):
    try:
        connection.ensure_connection()
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        print(f"  database not ready ({exc.__class__.__name__}), retrying...", flush=True)
        connection.close()
        time.sleep(2)
sys.exit("Database is not reachable.")
PY

python manage.py migrate --noinput

if [ -n "${DJANGO_SUPERADMIN_EMAIL:-}" ]; then
    python manage.py bootstrap_superadmin --if-missing --no-input \
        --email "$DJANGO_SUPERADMIN_EMAIL" \
        --first-name "${DJANGO_SUPERADMIN_FIRST_NAME:-Super}" \
        --last-name "${DJANGO_SUPERADMIN_LAST_NAME:-Admin}"
fi

exec "$@"
