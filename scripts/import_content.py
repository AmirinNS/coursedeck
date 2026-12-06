"""Import a content catalog into MongoDB and print document counts."""

import argparse
import sys
from pathlib import Path

# Allow `uv run python scripts/import_content.py` from the repository root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules.catalog import CatalogError, import_catalog, import_if_changed
from modules.content import discover
from sources.config import CONTENT_ROOT, db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--content-root",
        default=CONTENT_ROOT,
        help="Path to the content directory",
    )
    parser.add_argument(
        "--if-changed",
        action="store_true",
        help="Skip the import when the content-tree hash has not changed.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Import regardless of the saved content hash.",
    )
    args = parser.parse_args()
    try:
        if args.if_changed or args.force:
            counts = import_if_changed(db, args.content_root, force=args.force)
        else:
            counts = import_catalog(db, discover(args.content_root), args.content_root)
    except (CatalogError, OSError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1
    if counts is None:
        print("content unchanged; import skipped")
        return 0
    print(
        f"created: {counts['created']}, "
        f"updated: {counts['updated']}, "
        f"unchanged: {counts['unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
