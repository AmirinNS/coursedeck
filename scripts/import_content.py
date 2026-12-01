"""Import a content catalog into MongoDB and print document counts."""

import argparse
import sys
from pathlib import Path

# Allow `uv run python scripts/import_content.py` from the repository root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules.catalog import (
    CatalogError,
    import_catalog,
    import_if_changed,
    load_catalog,
)
from sources.config import db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True, help="Path to catalog.json")
    parser.add_argument(
        "--if-changed",
        action="store_true",
        help="Skip the import when the catalog hash has not changed.",
    )
    args = parser.parse_args()
    catalog_path = Path(args.catalog)
    try:
        if args.if_changed:
            counts = import_if_changed(db, catalog_path)
        else:
            catalog = load_catalog(catalog_path)
            counts = import_catalog(db, catalog, catalog_path.resolve().parent)
    except (CatalogError, OSError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1
    if counts is None:
        print("catalog unchanged; import skipped")
        return 0
    print(
        f"created: {counts['created']}, "
        f"updated: {counts['updated']}, "
        f"unchanged: {counts['unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
