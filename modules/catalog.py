# Catalog validation and one-time notebook rendering. Direct PyMongo, no ORM.
import hashlib
import json
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter


class CatalogError(Exception):
    """A content problem with a plain message for the importer."""


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{label} must be a non-empty string.")
    return value.strip()


def _notebook_path(content_root, notebook):
    relative = Path(_text(notebook, "Lesson notebook"))
    if relative.is_absolute():
        raise CatalogError(f"Notebook path {notebook!r} must stay inside the content directory.")
    path = (content_root / relative).resolve()
    if not path.is_relative_to(content_root.resolve()):
        raise CatalogError(f"Notebook path {notebook!r} must stay inside the content directory.")
    return path


def load_catalog(path):
    """Load and validate a catalog, raising CatalogError on the first problem."""
    path = Path(path)
    content_root = path.resolve().parent
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CatalogError("Catalog is not valid JSON.") from exc
    except OSError as exc:
        raise CatalogError(f"Could not read catalog: {exc.strerror or exc}") from exc

    if not isinstance(catalog, dict):
        raise CatalogError("Catalog must be a JSON object.")
    courses = catalog.get("courses")
    lessons = catalog.get("lessons")
    if not isinstance(courses, list) or not isinstance(lessons, list):
        raise CatalogError("Catalog must contain courses and lessons lists.")

    terms = catalog.get("terms", [])
    if not isinstance(terms, list):
        raise CatalogError("Catalog terms must be a list.")
    term_slugs = set()
    for term in terms:
        if not isinstance(term, dict):
            raise CatalogError("Each term must be an object.")
        slug = _text(term.get("slug"), "Term slug")
        if slug in term_slugs:
            raise CatalogError(f"Duplicate term slug {slug!r}.")
        term_slugs.add(slug)
        _text(term.get("title"), f"Term {slug!r} title")

    course_slugs = set()
    for course in courses:
        if not isinstance(course, dict):
            raise CatalogError("Each course must be an object.")
        slug = _text(course.get("slug"), "Course slug")
        _text(course.get("title"), f"Course {slug!r} title")
        term = course.get("term")
        if term_slugs and term not in term_slugs:
            raise CatalogError(f"Unknown term {term!r} for course {slug!r}.")
        if slug in course_slugs:
            raise CatalogError(f"Duplicate course slug {slug!r}.")
        course_slugs.add(slug)

    lesson_slugs = set()
    for lesson in lessons:
        if not isinstance(lesson, dict):
            raise CatalogError("Each lesson must be an object.")
        slug = _text(lesson.get("slug"), "Lesson slug")
        _text(lesson.get("title"), f"Lesson {slug!r} title")
        if slug in lesson_slugs:
            raise CatalogError(f"Duplicate slug {slug!r}.")
        lesson_slugs.add(slug)
        course_slug = _text(lesson.get("course"), f"Lesson {slug!r} course")
        if course_slug not in course_slugs:
            raise CatalogError(f"Unknown course {course_slug!r} for lesson {slug!r}.")
        published = lesson.get("published")
        if not isinstance(published, bool):
            raise CatalogError(f"Lesson {slug!r} published must be true or false.")
        # Syllabus-only lessons (later terms) have no notebook yet.
        if published or lesson.get("notebook") is not None:
            _text(lesson.get("notebook"), f"Lesson {slug!r} notebook")
        if published and not _notebook_path(content_root, lesson["notebook"]).is_file():
            raise CatalogError(f"Notebook not found for published lesson {slug!r}.")

    return catalog


def catalog_hash(path):
    """Return the SHA-256 hash of a catalog file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def import_if_changed(db, path):
    """Import a catalog only when its hash differs from the last successful import."""
    path = Path(path)
    digest = catalog_hash(path)
    previous = db.content_imports.find_one({"_id": "catalog"})
    if previous and previous.get("catalog_hash") == digest:
        return None

    catalog = load_catalog(path)
    counts = import_catalog(db, catalog, path.resolve().parent)
    db.content_imports.replace_one(
        {"_id": "catalog"},
        {"_id": "catalog", "catalog_hash": digest},
        upsert=True,
    )
    return counts


def _course_document(course, published_terms):
    doc = {
        "slug": course["slug"].strip(),
        "title": course["title"].strip(),
        "term": course.get("term"),
        "order": course.get("order", 0),
        "published": bool(course.get("published", course.get("term") in published_terms)),
    }
    for key in ("summary", "description"):
        if isinstance(course.get(key), str):
            doc[key] = course[key].strip()
    return doc


def _term_document(term):
    return {
        "slug": term["slug"].strip(),
        "title": term["title"].strip(),
        "number": term.get("number", 0),
        "focus": term.get("focus", ""),
        "published": bool(term.get("published", False)),
    }


def _lesson_metadata(lesson):
    doc = {
        "slug": lesson["slug"].strip(),
        "course_slug": lesson["course"].strip(),
        "title": lesson["title"].strip(),
        "weeks": lesson.get("weeks", []),
        "order": lesson.get("order", 0),
        "published": lesson["published"],
        "notebook_path": (lesson.get("notebook") or "").strip() or None,
        "reelhost_video_id": lesson.get("reelhost_video_id"),
    }
    for key in ("code", "minutes"):
        if key in lesson:
            doc[key] = lesson[key]
    return doc


def _render_notebook(path):
    try:
        notebook = nbformat.read(path, as_version=4)
        nbformat.validate(notebook)
        exporter = HTMLExporter(template_name="basic")
        html, _ = exporter.from_notebook_node(notebook)
    except Exception as exc:
        raise CatalogError(f"Could not render notebook {path.name}: {exc}") from exc
    return html


def import_catalog(db, catalog, content_root):
    """Upsert courses and lessons, rendering only changed published notebooks.

    Returns created, updated and unchanged counts for published lessons.
    Course and unpublished-lesson upserts are not included in the counts.
    """
    content_root = Path(content_root)
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    db.courses.create_index("slug", unique=True)
    db.lessons.create_index("slug", unique=True)
    db.terms.create_index("slug", unique=True)

    for term in catalog.get("terms", []):
        doc = _term_document(term)
        existing = db.terms.find_one({"slug": doc["slug"]})
        if existing is None:
            db.terms.insert_one(doc)
        elif any(existing.get(key) != value for key, value in doc.items()):
            db.terms.replace_one({"_id": existing["_id"]}, doc)

    published_terms = {term["slug"] for term in catalog.get("terms", []) if term.get("published")}
    for course in catalog["courses"]:
        doc = _course_document(course, published_terms)
        existing = db.courses.find_one({"slug": doc["slug"]})
        if existing is None:
            db.courses.insert_one(doc)
        elif any(existing.get(key) != value for key, value in doc.items()):
            db.courses.replace_one({"_id": existing["_id"]}, doc)

    for lesson in catalog["lessons"]:
        doc = _lesson_metadata(lesson)
        existing = db.lessons.find_one({"slug": doc["slug"]})
        if doc["published"]:
            path = _notebook_path(content_root, doc["notebook_path"])
            content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            doc["content_hash"] = content_hash
            notebook_changed = (
                existing is None or existing.get("content_hash") != content_hash
            )
            metadata_changed = existing is None or any(
                existing.get(key) != value for key, value in doc.items()
            )
            if notebook_changed:
                doc["html"] = _render_notebook(path)
        else:
            metadata_changed = existing is None or any(
                existing.get(key) != value for key, value in doc.items()
            )
            if existing is None:
                db.lessons.insert_one(doc)
            elif metadata_changed:
                db.lessons.replace_one({"_id": existing["_id"]}, doc)
            continue

        if existing is None:
            db.lessons.insert_one(doc)
            counts["created"] += 1
        elif metadata_changed:
            db.lessons.replace_one({"_id": existing["_id"]}, doc)
            counts["updated"] += 1
        else:
            counts["unchanged"] += 1

    return counts
