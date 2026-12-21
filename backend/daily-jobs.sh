#!/bin/sh
# Runs once a day in its own container (service "jobs" in deploy/compose.yml).
# If a job fails, the reason is in the log and it is tried again the next day.
trap 'exit 0' TERM INT
while true; do
    python manage.py anonymize_old_data --apply || echo "anonymize_old_data FAILED"
    python manage.py clearsessions || echo "clearsessions FAILED"
    sleep 86400 &
    wait $! # so that the container stops at once
done
