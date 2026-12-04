#!/bin/sh
set -eu

DATA_DIR="${AI_COMM_DATA_DIR:-/mnt/workspace}"
ASSET_DIR="/app/platform_assets/bailian"
mkdir -p "$DATA_DIR/outputs" "$DATA_DIR/logs" "$DATA_DIR/assets"

if [ ! -f "$DATA_DIR/config.json" ]; then
    cp /app/config.example.json "$DATA_DIR/config.json"
fi

rm -rf /app/outputs /app/logs
ln -s "$DATA_DIR/outputs" /app/outputs
ln -s "$DATA_DIR/logs" /app/logs

if [ ! -s "$DATA_DIR/assets/search.sqlite3" ]; then
    cat "$ASSET_DIR"/search.sqlite3.xz.part-* | python -c 'import lzma, shutil, sys; shutil.copyfileobj(lzma.open(sys.stdin.buffer, "rb"), sys.stdout.buffer, 1024 * 1024)' > "$DATA_DIR/assets/search.sqlite3.tmp"
    mv "$DATA_DIR/assets/search.sqlite3.tmp" "$DATA_DIR/assets/search.sqlite3"
fi
rm -f "$ASSET_DIR/search.sqlite3"
ln -s "$DATA_DIR/assets/search.sqlite3" "$ASSET_DIR/search.sqlite3"

exec python web/app.py
