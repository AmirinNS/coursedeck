#!/bin/sh
set -eu

python scripts/import_content.py --catalog content/catalog.json --if-changed

exec python coursedeck.py
