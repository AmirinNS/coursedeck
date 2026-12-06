"""Validate a content tree without importing it or connecting to MongoDB."""

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import nbformat

from modules.catalog import CatalogError
from modules.content import discover
from modules.quiz import QuizError, load_quiz
from modules.site import load_site


def validate_content(content_root):
    """Return one plain error line per invalid manifest, quiz or notebook."""
    root = Path(content_root).resolve()
    errors = []
    try:
        catalog = discover(root)
        load_site(root)
    except CatalogError as exc:
        return [str(exc)]
    for lesson in catalog["lessons"]:
        path = root / lesson["notebook"]
        if path.is_file():
            try:
                notebook = nbformat.read(path, as_version=4)
                nbformat.validate(notebook)
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                nbformat.ValidationError,
            ) as exc:
                errors.append(f"{path}: {exc}")
        try:
            load_quiz(lesson["slug"], lesson["notebook"], root)
        except QuizError as exc:
            errors.append(f"{path.parent / 'quiz.json'}: {exc}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--content-root",
        default=os.environ.get("CONTENT_ROOT", "content"),
    )
    args = parser.parse_args()
    errors = validate_content(args.content_root)
    for error in errors:
        print(error)
    if errors:
        return 1
    print("Content is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
