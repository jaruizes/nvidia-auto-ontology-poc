#!/bin/sh
set -eu
case "$DATA_SCALE" in ''|*[!0-9]*) echo "DATA_SCALE must be an integer 1-10" >&2; exit 1;; esac
[ "$DATA_SCALE" -ge 1 ] && [ "$DATA_SCALE" -le 10 ] || exit 1
psql -X -v ON_ERROR_STOP=1 -v scale="$DATA_SCALE" -v reader_password="$READER_PASSWORD" --single-transaction -f /data/schema.sql -f /data/seed.sql -f /data/validate.sql -f /data/permissions.sql
