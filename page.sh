#!/bin/sh
# The demo page, with the real gate. Open http://localhost:8099 in a browser on this computer.
cd "$(dirname "$0")/page" && echo "Open http://localhost:8099 (Ctrl+C stops it)" && exec python3 -m http.server 8099 --bind 127.0.0.1
