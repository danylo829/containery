#!/bin/sh
set -e

MIGRATIONS_DIR="/containery_data/migrations"

if [ ! -d "$MIGRATIONS_DIR" ]; then
  echo "Initializing Flask-Migrate at $MIGRATIONS_DIR..."
  flask db init -d "$MIGRATIONS_DIR"
fi

echo "Applying database migrations..."
attempt=1
max_attempts=10
until flask db upgrade -d "$MIGRATIONS_DIR"; do
  if [ "$attempt" -ge "$max_attempts" ]; then
    echo "Database migration failed after ${max_attempts} attempts."
    exit 1
  fi
  echo "Migration attempt ${attempt}/${max_attempts} failed, retrying in 2s..."
  attempt=$((attempt + 1))
  sleep 2
done

echo "Starting Gunicorn..."
exec gunicorn
