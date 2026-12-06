"""Import a content catalog into MongoDB and print document counts."""

import argparse
import sys
from pathlib import Path

# Allow `uv run python scripts/import_content.py` from the repository root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from modules import final
from modules.catalog import CatalogError, import_catalog, import_if_changed
from modules.content import discover
from sources.config import CONTENT_ROOT, FINAL_KEYS_DIR, db


def import_content(db, content_root, keys_dir, *, if_changed=False, force=False):
    catalog = discover(content_root)
    finals = {}
    for course in catalog["courses"]:
        slug = course["slug"]
        pool = final.load_pool(content_root, slug)
        if pool is not None:
            finals[slug] = {
                "_id": slug,
                **pool,
                "keys": final.load_keys(content_root, keys_dir, slug, pool),
            }

    if if_changed or force:
        counts = import_if_changed(db, content_root, force=force)
    else:
        counts = import_catalog(db, catalog, content_root)

    # Replace the pool and its keys together, even when only the private file changed.
    for slug, document in finals.items():
        db.final_keys.replace_one({"_id": slug}, document, upsert=True)
    db.final_keys.delete_many({"_id": {"$nin": list(finals)}})
    return counts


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
        counts = import_content(
            db,
            args.content_root,
            FINAL_KEYS_DIR,
            if_changed=args.if_changed,
            force=args.force,
        )
    except (CatalogError, OSError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1
    if counts is None:
        print("catalog unchanged; final quizzes synchronized")
        return 0
    print(
        f"created: {counts['created']}, "
        f"updated: {counts['updated']}, "
        f"unchanged: {counts['unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
