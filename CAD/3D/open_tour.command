#!/bin/sh
# Opens the 360 walkthrough in your browser. It needs a tiny local web server to load the panoramas:
# keep this window open while you look around, close it (or press Ctrl+C) when done.
cd "$(dirname "$0")/tour"
(sleep 1; open http://localhost:8931/index.html) &
exec python3 -m http.server 8931 --bind 127.0.0.1
