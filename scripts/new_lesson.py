"""Create an unpublished lesson folder in an existing course."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import nbformat

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("course_slug")
    parser.add_argument("title")
    parser.add_argument(
        "--content-root", default=os.environ.get("CONTENT_ROOT", "content")
    )
    args = parser.parse_args()
    if not SLUG.fullmatch(args.course_slug) or not args.title.strip():
        parser.error("Use lowercase hyphenated slugs and a non-empty title.")
    title_slug = re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-")
    if not title_slug:
        parser.error("The title must contain letters or numbers.")
    lessons = (
        Path(args.content_root).resolve() / "courses" / args.course_slug / "lessons"
    )
    if not (lessons.parent / "course.json").is_file():
        parser.error(f"Course {args.course_slug!r} does not exist.")
    numbers = [
        int(match.group(1))
        for path in lessons.iterdir()
        if path.is_dir() and (match := re.match(r"(\d{2,})-", path.name))
    ]
    folder = lessons / f"{max(numbers, default=0) + 1:02d}-{title_slug}"
    if folder.exists():
        parser.error(f"{folder} already exists.")
    folder.mkdir(parents=True)
    data = json.loads(
        (REPO_ROOT / "scripts/stubs/lesson.json").read_text(encoding="utf-8")
    )
    data["title"] = args.title.strip()
    (folder / "lesson.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )
    notebook = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_markdown_cell(f"# {args.title.strip()}")]
    )
    nbformat.write(notebook, folder / "lesson.ipynb")
    print(folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
