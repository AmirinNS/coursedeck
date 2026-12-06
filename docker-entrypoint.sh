#!/bin/sh
set -eu

python scripts/validate_content.py
python scripts/import_content.py --if-changed

exec python coursedeck.py
