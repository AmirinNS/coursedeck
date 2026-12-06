"""Create an unpublished course folder in CONTENT_ROOT."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("title")
    parser.add_argument(
        "--content-root", default=os.environ.get("CONTENT_ROOT", "content")
    )
    args = parser.parse_args()
    if not SLUG.fullmatch(args.slug) or not args.title.strip():
        parser.error("Use a lowercase hyphenated slug and a non-empty title.")
    course = Path(args.content_root).resolve() / "courses" / args.slug
    if course.exists():
        parser.error(f"{course} already exists.")
    for folder in ("data", "assets", "lessons"):
        (course / folder).mkdir(parents=True)
    data = json.loads(
        (REPO_ROOT / "scripts/stubs/course.json").read_text(encoding="utf-8")
    )
    terms_path = Path(args.content_root).resolve() / "terms.json"
    if terms_path.is_file():
        terms = json.loads(terms_path.read_text(encoding="utf-8"))
        published = [term for term in terms if term.get("published") is True]
        if published:
            term = min(published, key=lambda item: item.get("number", 0))
            data["term"] = term["slug"]
    data["title"] = args.title.strip()
    (course / "course.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )
    print(course)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
